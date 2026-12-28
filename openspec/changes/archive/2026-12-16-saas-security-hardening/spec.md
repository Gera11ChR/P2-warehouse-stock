# Spec — saas-security-hardening: Admin Login TOTP, Destructive Step-Up, HTTP Hardening

**Change ID:** `saas-security-hardening` · **Branch:** `feat/saas-security-hardening` (from `P2-Implementations` `19ed2b9`) · **Version:** v1.1 (2026-12-16, lean-scope revision r2) · **Status:** Checkpoint AB APPROVED 2026-12-16 (D1–D3); T01–T08 complete (verifier PASS); T09/T10 pending owner gates
**Governance:** `docs/constitution.md` (v3), `AGENTS.md`. Identity/tenant/MFA/RBAC baseline: archived S01 change `2026-11-s01-identidad-tenant-rbac/`. This change **amends** its REQ-AUTHN-009 as stated in §4.1 and §4.3; every other S01 requirement is unchanged.
**Companions:** `proposal.md`, `EARS.md` (derived), `plan.md`, `tasks.md`. This file is canonical; if `EARS.md` differs, this file prevails.

Decision tags `[D#]` refer to the owner decisions in `proposal.md` §6. The owner ratified them at Checkpoint AB (2026-12-16).

## 1. Purpose
- Require a second factor (offline TOTP) before any PA or OA session can act.
- Require step-up TOTP before destructive stock, movement and Unit operations.
- Send standard browser security headers and limit request body size.
- Prove SZ/TC tenant and Unit isolation over real login.

Stock logic, the ledger, the API contract and the SZ/TC login experience stay as they are.

## 2. Glossary
- **Admin role:** `PA` (Administrador de Plataforma) or `OA` (Administrador de Organización).
- **MFA-pending session:** a session issued to an admin role after a valid password and before a valid login TOTP (`sessions.mfa_pending = true`). An **active session** is any session that is not pending.
- **Elevation:** the existing 5-minute step-up window (`sessions.elevated_until`, `MFA_ELEVATION_TTL_SECONDS`).
- **Pre-MFA routes:** `POST /api/v1/auth/totp/verify` and `POST /api/v1/auth/logout`.
- **Destructive routes:** the 5 `inv_stock.admin` routes that overwrite, reduce or delete stock, plus `POST /api/v1/movimientos/{movimiento_id}/cancelar` and `DELETE /api/v1/equipos/{equipo_id}`. The full list is in REQ-STEP-001; the classification of all 8 `inv_stock.admin` routes is in `proposal.md` §6 (D3).
- **Bulk routes:** the multi-line batch writes `POST /api/v1/movimientos`, `PATCH /api/v1/movimientos/{movimiento_id}` and `POST /api/v1/equipos/{equipo_id}/referencia`.
- **TOTP limits:** the existing two-layer throttle, unchanged by this change:
  - per challenge, the 5th wrong code on a session closes it (`429 MFA_CHALLENGE_CLOSED`);
  - per login, 3 closed challenges within 15 minutes block verification until 15 minutes after the last one (`429 MFA_THROTTLED`).

  The separate password throttle locks a login for 15 minutes after 5 failures within 15 minutes. `proposal.md` §2 reconciles this with the brief's "5 attempts / 15-minute lockout".
- **Host operator:** the person running the provisioning CLI on the server host with access to the control DB. This is not an HTTP identity.

## 3. Scope
**In:**
- the pending-session state and login TOTP (backend and frontend);
- control migration `0002`;
- the CLI enrollment bootstrap;
- the `ROUTE_MFA` expansion and frontend step-up wiring;
- the security-header and body-size middlewares;
- isolation, MFA and header tests;
- the root `.gitignore`.

**Out:** see `proposal.md` §4.

## 4. Requirements

### 4.1 MFA — login TOTP for admin roles

### Requirement: REQ-MFA-001 Pending session for admin logins
WHEN a PA or OA account submits a valid password to `POST /api/v1/auth/login`, THE SYSTEM SHALL issue an MFA-pending session instead of an active session, returning the existing `AuthResponse` shape with `permissions: []` and a usable `csrf_token`. [D1]

#### Scenario: MFA-001.1 — OA login is pending
- GIVEN an active OA account with a TOTP secret
- WHEN it logs in with the right password
- THEN the response is `200` with `Set-Cookie: p2_session=…`, `role = "OA"`, `permissions = []` and a non-empty `csrf_token`
- AND the session row has `mfa_pending = true`

#### Scenario: MFA-001.2 — PA login is pending
- GIVEN an active PA account with a TOTP secret
- WHEN it logs in with the right password
- THEN the response is `200`, `permissions = []`, and the session row has `mfa_pending = true`

### Requirement: REQ-MFA-002 Pending session confinement
WHILE a session is MFA-pending, THE SYSTEM SHALL answer every request that resolves a principal, except the pre-MFA routes, with `401` and code `MFA_LOGIN_REQUIRED`, before any permission check and without opening any tenant database connection.

#### Scenario: MFA-002.1 — `/auth/me` refused
- GIVEN an OA MFA-pending session
- WHEN it sends `GET /api/v1/auth/me`
- THEN the response is `401` with `error.code = "MFA_LOGIN_REQUIRED"`

#### Scenario: MFA-002.2 — OA business routes refused
- GIVEN an OA MFA-pending session
- WHEN it sends `GET /api/v1/equipos` and `POST /api/v1/inventario/sumar-cantidad` (valid CSRF)
- THEN both answer `401 MFA_LOGIN_REQUIRED`, no tenant connection is opened, and no stock row changes

#### Scenario: MFA-002.3 — PA platform routes refused
- GIVEN a PA MFA-pending session
- WHEN it sends `GET /api/v1/plataforma/organizaciones`
- THEN the response is `401 MFA_LOGIN_REQUIRED`

#### Scenario: MFA-002.4 — logout allowed
- GIVEN an MFA-pending session
- WHEN it sends `POST /api/v1/auth/logout` with its CSRF token
- THEN the response is `204` and the session is revoked

### Requirement: REQ-MFA-003 Completing the login challenge
WHEN an MFA-pending session submits a valid TOTP code to `POST /api/v1/auth/totp/verify`, THE SYSTEM SHALL, in one transaction:
- revoke the pending session;
- issue a fresh active session with a new token, a new CSRF binding and the standard elevation, set through a new `p2_session` cookie in the same response;
- record an `mfa` success event and a `session` event marked as rotated in the security audit.

The new session's CSRF token SHALL be obtainable through `GET /api/v1/auth/me`, with no change to the `totp/verify` response schema. [D1]

#### Scenario: MFA-003.1 — valid code rotates into an active session
- GIVEN an OA MFA-pending session
- WHEN it verifies a valid code
- THEN `totp/verify` answers `200` with `elevated_until` and a `Set-Cookie: p2_session=…` whose token differs from the pending one
- AND the pending session row has `revoked_at` set, and the new row has `mfa_pending = false` and `elevated_until` set
- AND with the new cookie, `GET /api/v1/auth/me` answers `200` with the OA's full permission set and a `csrf_token`, and `GET /api/v1/equipos` answers `200`

#### Scenario: MFA-003.2 — invalid code keeps it pending
- GIVEN an OA MFA-pending session
- WHEN it verifies a wrong 6-digit code
- THEN `totp/verify` answers with the existing MFA failure, and `GET /api/v1/auth/me` still answers `401 MFA_LOGIN_REQUIRED`

#### Scenario: MFA-003.3 — the pending cookie is dead after rotation
- GIVEN an OA that completed MFA-003.1 and still holds the old pending cookie and its CSRF token
- WHEN it sends `GET /api/v1/auth/me`, `GET /api/v1/equipos`, `POST /api/v1/auth/totp/verify` and `POST /api/v1/auth/logout` with the old cookie
- THEN each answers `401 SESSION_INVALID`, and the new session stays valid

### Requirement: REQ-MFA-004 Throttling preserved; closed challenge ends the login
IF an MFA-pending session's TOTP challenge closes, THEN THE SYSTEM SHALL revoke that session. The TOTP limits (glossary) SHALL keep their current values and behaviour:
- the challenge closes on the 5th wrong code for the same session;
- 3 closed challenges for the same login within 15 minutes block verification until 15 minutes after the last one;
- a TOTP step is never accepted twice.

The password login throttle SHALL also stay unchanged.

#### Scenario: MFA-004.1 — five failures revoke the pending session
- GIVEN an OA MFA-pending session
- WHEN it submits 5 wrong codes
- THEN the 5th answer is `429 MFA_CHALLENGE_CLOSED`
- AND any next request with that cookie answers `401 SESSION_INVALID`

#### Scenario: MFA-004.2 — closed-challenge lockout applies to login
- GIVEN 3 closed challenges for the same OA login within 15 minutes
- WHEN that OA logs in again and submits a valid code
- THEN `totp/verify` answers `429 MFA_THROTTLED` and the session stays pending

### Requirement: REQ-MFA-005 Short pending lifetime
THE SYSTEM SHALL treat an MFA-pending session as invalid once 300 seconds have passed since its creation, like any expired session.

#### Scenario: MFA-005.1 — pending session expires
- GIVEN an MFA-pending session created at `t`
- WHEN it is validated at `t + 301 s`
- THEN validation fails with `SESSION_INVALID`

### Requirement: REQ-MFA-006 Unenrolled admins fail closed
IF a PA or OA account without a TOTP secret submits a valid password, THEN THE SYSTEM SHALL create no session, answer `403` with code `MFA_ENROLLMENT_REQUIRED`, and record the refusal in the security audit. [D2]

#### Scenario: MFA-006.1 — OA without secret refused
- GIVEN an active OA account whose `totp_secret_enc` is `NULL`
- WHEN it logs in with the right password
- THEN the response is `403 MFA_ENROLLMENT_REQUIRED`, no `p2_session` cookie is set, no session row is added, and one audit event records the refusal

### Requirement: REQ-MFA-007 SZ and TC login unchanged
WHEN an SZ or TC account submits a valid password, THE SYSTEM SHALL issue an active session with its effective permissions, exactly as before this change.

#### Scenario: MFA-007.1 — SZ and TC enter directly
- GIVEN active SZ and TC accounts without TOTP secrets
- WHEN each logs in
- THEN `mfa_pending = false`, `permissions` is the effective set
- AND `GET /api/v1/auth/me` and a permitted `GET /api/v1/equipos` answer `200`

### Requirement: REQ-MFA-008 Existing admin sessions at rollout
WHEN control migration `0002` is applied, THE SYSTEM SHALL revoke every unrevoked session that belongs to a PA or OA account and SHALL leave SZ/TC sessions untouched. [D1]

#### Scenario: MFA-008.1 — upgrade revokes admin sessions only
- GIVEN a disposable control DB at `0001` with live sessions for PA, OA, SZ and TC
- WHEN it is upgraded to `0002`
- THEN the PA and OA sessions have `revoked_at` set, the SZ and TC sessions do not, and every row has `mfa_pending = false`

### Requirement: REQ-MFA-009 Login view TOTP step
WHEN the login response's role is PA or OA, THE SYSTEM's login view SHALL show a 6-digit TOTP step and enter the application only after `POST /auth/totp/verify` succeeds and `GET /auth/me` returns the principal. Cancelling SHALL log out. All new UI text SHALL be Spanish. [D1]

#### Scenario: MFA-009.1 — OA two-step login
- GIVEN the login view
- WHEN an OA submits a valid password and then a valid code
- THEN the code step appears after the password, and the application opens only after verification
- AND the application uses the CSRF token returned by `GET /auth/me` after verification, not the one from the login response

#### Scenario: MFA-009.2 — SZ single step
- GIVEN the login view
- WHEN an SZ submits a valid password
- THEN the application opens with no code step

#### Scenario: MFA-009.3 — wrong code and enrollment message
- GIVEN the code step
- WHEN the code is rejected
- THEN a Spanish error is shown and the step stays open
- AND WHEN the login answers `403 MFA_ENROLLMENT_REQUIRED`, a Spanish message tells the user to ask the server administrator to configure TOTP

#### Scenario: MFA-009.4 — cancel logs out
- GIVEN the code step
- WHEN the user cancels
- THEN `POST /auth/logout` is sent and the password form is shown again

### 4.2 ENR — enrollment bootstrap

### Requirement: REQ-ENR-001 Host-local admin TOTP enrollment
WHEN the host operator runs the provisioning CLI subcommand `enroll-admin-totp --login <login>` for an active PA or OA account without a TOTP secret, THE SYSTEM SHALL:
- require the login to be typed again as confirmation;
- generate a fresh secret and show it once;
- store it encrypted, together with the accepted step, only after a valid confirmation code;
- revoke the account's sessions;
- record an audit event.

IF the account is not PA/OA, is inactive, already has a secret, or the code is invalid, THEN it SHALL refuse with no change. `recover-admin` stays the path to replace an existing secret. [D2]

#### Scenario: ENR-001.1 — enrollment succeeds
- GIVEN an active OA with a password and no TOTP secret
- WHEN the operator confirms the login and enters a valid code
- THEN `totp_secret_enc` and `totp_last_step` are set, the account's sessions are revoked, and one `identity` audit event with `action = "enroll-admin-totp"` and `result = "success"` exists

#### Scenario: ENR-001.2 — already enrolled refused
- GIVEN an OA that already has a TOTP secret
- WHEN the subcommand runs
- THEN it exits non-zero, nothing changes, and a denial is audited

#### Scenario: ENR-001.3 — non-admin refused
- GIVEN an SZ account
- WHEN the subcommand runs for it
- THEN it exits non-zero and nothing changes

#### Scenario: ENR-001.4 — invalid code changes nothing
- GIVEN an eligible OA
- WHEN the confirmation code is wrong
- THEN no secret is stored and no session is revoked

### Requirement: REQ-ENR-002 Enrollment preflight listing
THE SYSTEM SHALL provide `enroll-admin-totp --list`, which prints the login and role of every active PA/OA account without a TOTP secret, never prints a secret, and exits non-zero when the list is not empty.

#### Scenario: ENR-002.1 — preflight
- GIVEN one enrolled OA, one unenrolled OA and one unenrolled SZ
- WHEN `--list` runs
- THEN it prints only the unenrolled OA's login and role, and exits non-zero
- AND after that OA is enrolled, it prints nothing and exits `0`

### 4.3 STEP — step-up on destructive routes

### Requirement: REQ-STEP-001 Destructive routes require elevation
THE SYSTEM SHALL include in `ROUTE_MFA`, in addition to its 6 existing routes, exactly these routes, and SHALL answer them with `403 MFA_REQUIRED` and no data change when the session has no valid elevation [D3]:
- `POST /api/v1/ajustes/stock-almacen`
- `POST /api/v1/fibra/ajuste`
- `PATCH /api/v1/fibra/materiales/{material_id}`
- `DELETE /api/v1/fibra/materiales/{material_id}`
- `POST /api/v1/inventario/mover`
- `POST /api/v1/movimientos/{movimiento_id}/cancelar`
- `DELETE /api/v1/equipos/{equipo_id}`

#### Scenario: STEP-001.1 — stock routes without elevation
- GIVEN an active OA session whose elevation has expired
- WHEN it calls each of the 5 destructive `inv_stock.admin` routes with a valid body
- THEN each answers `403 MFA_REQUIRED`, and no stock, valuation or ledger row changes

#### Scenario: STEP-001.2 — cancellation without elevation
- GIVEN an active OA session without elevation and a confirmed movement
- WHEN it calls `POST /api/v1/movimientos/{id}/cancelar`
- THEN the answer is `403 MFA_REQUIRED` and the movement keeps its state

#### Scenario: STEP-001.3 — Unit deletion without elevation
- GIVEN an active OA session without elevation and an existing Unit
- WHEN it calls `DELETE /api/v1/equipos/{id}`
- THEN the answer is `403 MFA_REQUIRED` and the Unit still exists

#### Scenario: STEP-001.4 — with elevation, and exact set
- GIVEN the same OA after a valid `totp/verify`
- WHEN it repeats one call from each of STEP-001.1–3
- THEN each reaches its handler (the existing success or business answer, not `403 MFA_REQUIRED`)
- AND `ROUTE_MFA` equals the 6 existing routes plus the 7 listed (13 in total), and no other route
- AND the additive routes `POST /api/v1/ajustes/carga-inicial`, `POST /api/v1/fibra/carga-inicial` and `POST /api/v1/inventario/sumar-cantidad` still reach their handlers without elevation

### Requirement: REQ-STEP-002 Frontend step-up on destructive actions
WHEN a destructive operation started from the UI answers `403 MFA_REQUIRED`, THE SYSTEM's frontend SHALL open the existing TOTP elevation dialog and retry the operation once, only after a successful verification; cancelling SHALL leave the data unchanged and show no error toast.

#### Scenario: STEP-002.1 — dialog and single retry
- GIVEN the Inventario FO, Sección General, Transferencias and Inventario por Unidades screens
- WHEN their material edit/delete, Mover, movement cancel and Unit-delete actions receive `403 MFA_REQUIRED`
- THEN the TOTP dialog opens
- AND after verification the request is sent exactly once more
- AND on cancel it is not resent

### 4.4 HTTP — security headers and request size

### Requirement: REQ-HTTP-001 Security headers on every response
THE SYSTEM SHALL add these headers to every HTTP response it sends, including API, SPA static, error, `404`, `413` and unhandled-exception `500` responses, without replacing a value that a handler already set:
- `Strict-Transport-Security: max-age=31536000; includeSubDomains`
- `X-Content-Type-Options: nosniff`
- `X-Frame-Options: DENY`
- `Referrer-Policy: no-referrer`
- `Content-Security-Policy: default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; font-src 'self'; connect-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'self'`

#### Scenario: HTTP-001.1 — health endpoint
- GIVEN the app
- WHEN a client sends `GET /api/v1/health`
- THEN the response is `200` and carries all five headers with exactly the values above

#### Scenario: HTTP-001.2 — SPA root
- GIVEN `P2_FRONTEND_DIST` pointing to a dist directory
- WHEN a client sends `GET /` and `GET /assets/<file>.js`
- THEN both answer `200` with all five headers

#### Scenario: HTTP-001.3 — errors carry headers
- GIVEN the app with no SPA mount
- WHEN a client sends `GET /`, which returns `404`, and `GET /api/v1/auth/me` without a cookie, which returns `401`
- THEN both responses carry all five headers

#### Scenario: HTTP-001.4 — unhandled exception
- GIVEN a route that raises an exception no handler catches
- WHEN a client calls it
- THEN the response is `500` and carries all five headers
- AND the exception still reaches the server's error log

### Requirement: REQ-HTTP-002 Pure ASGI implementation
THE SYSTEM SHALL implement the header and size-guard middlewares as pure ASGI callables (not `BaseHTTPMiddleware`), registered in `backend/app/main.py` as the outermost middlewares, passing non-HTTP scopes through untouched and keeping streamed responses streamed.

#### Scenario: HTTP-002.1 — structure
- GIVEN the app
- WHEN its middleware stack is inspected
- THEN the two outermost entries are the new classes, neither subclasses `BaseHTTPMiddleware`
- AND an XLSX report download still returns its bytes with `Content-Disposition` and the five headers

### Requirement: REQ-HTTP-003 CSP compatible with the built SPA
THE SYSTEM SHALL run the production build (`pnpm build`) served in LAN mode under the CSP of REQ-HTTP-001 with no CSP violation. IF a violation is observed, THEN the policy SHALL be relaxed only by the minimum directive source needed, and that change SHALL be recorded in this requirement before the task closes.

#### Scenario: HTTP-003.1 — staged browser load
- GIVEN the built SPA served by the staged LAN-mode backend
- WHEN a browser loads `/`, logs in as OA (with TOTP) and as SZ, and opens every page in the sidebar
- THEN the console shows no CSP violation and every page renders

### Requirement: REQ-HTTP-004 Request body size guard
IF a request body exceeds 1 MiB, or 8 MiB on the bulk routes, as declared by `Content-Length` or as counted while it streams, THEN THE SYSTEM SHALL answer `413` with code `PAYLOAD_TOO_LARGE` in the standard error envelope (`{"error": {"code", "message", "coordinates"}}`) without the route handler running.

#### Scenario: HTTP-004.1 — declared length over the limit
- GIVEN a `POST /api/v1/usuarios` with `Content-Length: 1048577`
- WHEN it is sent
- THEN the answer is `413 PAYLOAD_TOO_LARGE`, and neither the handler nor authentication runs

#### Scenario: HTTP-004.2 — streamed body over the limit
- GIVEN a chunked `POST /api/v1/usuarios` body of 1 MiB + 1 byte with no `Content-Length`
- WHEN it is sent
- THEN the answer is `413 PAYLOAD_TOO_LARGE` in the standard envelope (not FastAPI's `400` body-parse error), with all five headers
- AND the handler does not run

#### Scenario: HTTP-004.3 — bulk allowance
- GIVEN a 2 MiB body to `POST /api/v1/movimientos`
- WHEN it is sent
- THEN the answer is not `413` (the request reaches the normal auth and validation path)
- AND a body of 8 MiB + 1 byte to the same route answers `413`

#### Scenario: HTTP-004.4 — at the limit
- GIVEN a body of exactly 1 MiB on a non-bulk route
- WHEN it is sent
- THEN the answer is not `413`

### 4.5 ISO — tenant and Unit isolation proof (SZ/TC)

### Requirement: REQ-ISO-001 Cross-tenant isolation for SZ and TC
THE SYSTEM SHALL serve SZ and TC sessions of organization A only from A's tenant database, so that no read or write by them returns, changes or connects to organization B's data, whatever identifiers the request contains.

#### Scenario: ISO-001.1 — SZ of A
- GIVEN organizations A and B with distinct marker Units and materials, and an SZ of A with Unit and inventory grants
- WHEN it logs in and lists Units, inventory and reports, and requests a Unit id that exists only in B
- THEN only A's markers appear, the B-only id answers `403`/`404` with no B data, and the tenant spy shows connections to A's database only

#### Scenario: ISO-001.2 — TC of A
- GIVEN the same world and a TC of A
- WHEN it logs in and lists Units, and posts a consumption for a Unit id that exists only in B
- THEN only A's markers appear, the post is denied, no B row changes, and only A's database is connected

### Requirement: REQ-ISO-002 Unit-level isolation for SZ and TC
WHILE an SZ or TC account is assigned only to Unit U1 of its organization, THE SYSTEM SHALL deny its requests on any other Unit U2 of the same organization and SHALL leave U2 out of its lists and reports.

#### Scenario: ISO-002.1 — SZ on an unassigned Unit
- GIVEN an SZ assigned to U1 only
- WHEN it requests U2's detail, inventory, follow-ups, activities and reference
- THEN each answers `403`
- AND `GET /api/v1/equipos` and the Unit reports list U1 only

#### Scenario: ISO-002.2 — TC on an unassigned Unit
- GIVEN a TC assigned to U1 only
- WHEN it posts a consumption or an activity on U2
- THEN each answers `403`, and no U2 stock, follow-up or ledger row changes

### 4.6 REPO — repository hygiene

### Requirement: REQ-REPO-001 Root ignore rules
THE SYSTEM's repository SHALL contain a root `.gitignore` with the root-anchored rules `/.env`, `/*.key` and `/*-key.pem`, without ignoring any tracked file such as `backend/.env.example` or `frontend/.env.example`.

#### Scenario: REPO-001.1 — ignore check
- GIVEN the root `.gitignore`
- WHEN `git check-ignore` runs on `.env`, `x.key`, `server-key.pem`, `backend/.env.example` and `frontend/.env.example`
- THEN the first three are ignored by the root `.gitignore`, the two examples are not ignored, and `git ls-files -i -c --exclude-standard` is empty

### 4.7 OPS — contract, migration and regression

### Requirement: REQ-OPS-001 No API contract change
THE SYSTEM SHALL keep every frozen OpenAPI snapshot (`hashrelation/s01/t25`, `s02/t09`, `s03/t05`, `s06/t01`) byte-identical, and the live export SHALL equal the `s06/t01` snapshot. [D1]

#### Scenario: OPS-001.1 — contract suites
- GIVEN the change applied
- WHEN `tests/test_openapi_contract*.py` runs
- THEN every contract test passes and `git diff -- hashrelation/` is empty

### Requirement: REQ-OPS-002 Control migration and gated rollout
THE SYSTEM SHALL:
- add `sessions.mfa_pending`, and the control runtime role's SELECT and INSERT column grants on it, only through a new control revision `0002`, which applies and downgrades cleanly on a disposable cluster;
- set `EXPECTED_CONTROL_REVISION` to `0002` wherever it is declared;
- add no tenant migration.

The operational upgrade of the control database SHALL be a separate OWNER GATE, executed only after a verified backup and an empty `enroll-admin-totp --list`, re-checked after the backend stops. [D1, D2]

#### Scenario: OPS-002.1 — upgrade and downgrade
- GIVEN a disposable control DB at `0001`
- WHEN it is upgraded to `0002` and downgraded to `0001`
- THEN both succeed, and the column exists only at `0002`

#### Scenario: OPS-002.2 — revision checks
- GIVEN the provisioning CLI and the production-target check
- WHEN they run against a control DB at `0002`
- THEN they accept it, and a control DB at `0001` is refused as before

### Requirement: REQ-OPS-003 No dependency change
THE SYSTEM SHALL add no backend or frontend dependency and change no lockfile, `pyproject.toml` or `package.json`.

#### Scenario: OPS-003.1 — diff check
- GIVEN the final diff
- WHEN it is listed
- THEN it contains no `uv.lock`, `pnpm-lock.yaml`, `pyproject.toml` or `package.json`

### Requirement: REQ-OPS-004 Full regression
THE SYSTEM SHALL pass every applicable suite (backend `pytest`, `sql_tests`, mypy, frontend tests, lint and build) with no new failure. Any remaining failure SHALL be a documented pre-existing one, named explicitly in the evidence; today that is `test_s06_metricas::test_metricas_volumen`, an in-suite timing failure.

#### Scenario: OPS-004.1 — regression gate
- GIVEN the change applied
- WHEN the full suites run sequentially, once
- THEN every failure is a documented pre-existing one, named in the evidence, and none is new

## 5. Traceability summary
24 requirements / 49 scenarios: MFA 9/19, ENR 2/5, STEP 2/5, HTTP 4/10, ISO 2/4, REPO 1/1, OPS 4/5. Task mapping: `tasks.md` §2.
