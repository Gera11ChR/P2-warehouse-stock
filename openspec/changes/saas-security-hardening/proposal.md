# Proposal — saas-security-hardening: Admin Login TOTP, Destructive Step-Up, HTTP Hardening

**Change ID:** `saas-security-hardening` · **Branch:** `feat/saas-security-hardening` (from `P2-Implementations` `19ed2b9`) · **Status:** Checkpoint AB APPROVED 2026-12-16 (D1–D3); T01–T08 complete (verifier PASS); T09/T10 pending owner gates · **Type:** standalone change (not a season)
**Governance:** `docs/constitution.md` v3 (principles 1–6), `AGENTS.md`. Identity/tenant/MFA/RBAC baseline: archived S01 change `2026-11-s01-identidad-tenant-rbac/`. **This change amends that baseline:** REQ-AUTHN-009 (MFA at the privilege boundary) gains a login-time TOTP for PA/OA, and more routes require step-up. That is an auth-policy change and needs owner approval at Checkpoint AB.
**Companions:** `spec.md` (canonical), `EARS.md` (derived), `plan.md`, `tasks.md`.

## 1. Motivation
A read-only security audit of the LAN deployment (2026-12-15; kept outside the repository, historical and not authoritative) found three gaps that this change closes:
- **A stolen password is enough.** PA and OA log in with a password only. With an OA password alone, someone can overwrite stock, cancel movements and delete Units, because none of those routes asks for MFA (audit item 3.6).
- **No browser security headers.** `/` and `/api/v1/health` send no HSTS, CSP, X-Frame-Options, X-Content-Type-Options or Referrer-Policy (audit item 3.10). There is also no explicit limit on request body size.
- **Gaps in the root `.gitignore`.** `.env`, `*.key` and `*-key.pem` at the repository root are not ignored (audit item 5.3).

The change also adds real-login tests for SZ/TC tenant and Unit isolation, which the audit listed as untested.

## 2. Current state (verified at `19ed2b9`)
- **Login** (`app/auth/router.py::login`): a valid password gives every role an active session right away. Nothing records whether TOTP has been completed. `create_session(previous_token=…)` already revokes the caller's previous session token when it issues a new one.
- **TOTP limits as implemented** (`app/auth/totp.py`, defaults in `app/config.py`, each overridable by a `P2_TOTP_*` setting). There are two layers:
  - **Per challenge (per session):** `sessions.totp_failures` counts wrong codes. The 5th wrong code (`TOTP_MAX_ATTEMPTS = 5`) closes the challenge with `429 MFA_CHALLENGE_CLOSED`, and that session cannot verify again. The counter has no time window and resets to `0` on success.
  - **Per login:** closed challenges are counted from `security_audit` (`event = 'mfa'`, `result = 'closed'`). When the same login has 3 within 15 minutes (`TOTP_CLOSED_CHALLENGE_LIMIT = 3`, window `900 s`), every verification for that login answers `429 MFA_THROTTLED` until 15 minutes after the last closed challenge (`TOTP_ELEVATION_BLOCK_SECONDS = 900`).
  - A TOTP step is never accepted twice (`accounts.totp_last_step`).
  - **Reconciliation with the brief.** The brief's "5 attempts / 15-minute lockout" is these two layers together: 5 wrong codes close one challenge, and the 15-minute lockout needs 3 closed challenges (15 wrong codes) within 15 minutes. A single closed challenge never locks the account for 15 minutes. The separate *password* throttle in `app/auth/throttle.py` is a literal "5 failures per login within 15 minutes → 15-minute lockout", plus 20 failures per source within 15 minutes. All of these values stay unchanged.
- **Step-up** (`app/auth/permissions.py::ROUTE_MFA`, enforced in `app/security.py::authorize`): 6 routes, covering users, permissions and platform. Nothing that changes stock is in the list.
- **Behaviour of the 8 `inv_stock.admin` routes**, read from their handlers and PL/pgSQL functions (tenant revision `0027`). The final classification is in §6, decision D3.
- **Identity dependency:** every protected route resolves its principal through `app/auth/principal.py::get_principal`, which already validates the session, CSRF/Origin and organization.
- **Control DB:** `alembic_control` is at `0001`. `sessions` has no column for a pre-MFA state. The runtime role's grants on `sessions` are column-level. `EXPECTED_CONTROL_REVISION = "0001"` appears in `app/provisioning/cli.py` and `app/provisioning/production_target.py`.
- **TOTP enrollment:**
  - It exists only in the host-local CLI: `create-platform-admin`, `activate-org-admin`, and `recover-admin`, which replaces both password and TOTP and refuses accounts that aren't enrolled.
  - An OA created with `POST /usuarios`, or an SZ/TC promoted to OA with `PATCH /usuarios/{id}`, **has no TOTP secret**, and no path enrolls one today.
- **HTTP:**
  - `app/main.py` has `CORSMiddleware` and an `@app.middleware("http")` trace middleware (a `BaseHTTPMiddleware`). There are no security headers and no body-size guard.
  - Starlette (1.9.0, with FastAPI 0.159.1) places `ServerErrorMiddleware` *outside* everything registered with `add_middleware`. Its unhandled-exception `500` would therefore skip a header middleware registered that way.
  - FastAPI turns any exception raised while it reads a request body into `400 There was an error parsing the body` (`fastapi/routing.py`). A size guard that raises from `receive` would therefore produce a 400, not a 413.
  - No endpoint accepts file uploads. Every JSON body is small. The only multi-line batch writes are the movement draft (`POST /movimientos`, `PATCH /movimientos/{id}`, `detalle` with no upper bound) and the Referencia "alta masiva" (`POST /equipos/{id}/referencia`, up to 50 lines). The two `carga-inicial` routes take **one** material per request.
- **Frontend:**
  - `LoginPage.tsx` → `AuthProvider` → `POST /auth/login`, then the app.
  - `useElevacion` + `ElevacionTotpDialog` already handle `403 MFA_REQUIRED` on Usuarios, Permisos and Plataforma.
  - The built `index.html` has no inline script or style; CSS and JS are same-origin files under `/assets/`.

## 3. Change
- **Login TOTP for PA/OA (backend):**
  - A valid password gives a PA/OA account an **MFA-pending session**. It lasts at most 5 minutes and can only call `POST /auth/totp/verify` and `POST /auth/logout`; any other route returns `401 MFA_LOGIN_REQUIRED`.
  - A valid code **revokes the pending session and issues a fresh active session**: a new token in a new `p2_session` cookie, and a new CSRF binding that the client reads from `GET /auth/me`. It also opens the standard 5-minute elevation. The pending cookie is dead from then on.
  - 5 wrong codes close the challenge and revoke the pending session.
  - SZ/TC logins don't change.
  - A PA/OA account without a TOTP secret is refused at login with `403 MFA_ENROLLMENT_REQUIRED`, and no session is created.
  - Schema: one new control-DB column, `sessions.mfa_pending` (control migration `0002`), plus the runtime role's SELECT/INSERT column grants on it. The migration also revokes active PA/OA sessions.
- **Enrollment bootstrap (CLI):** a new host-local subcommand, `enroll-admin-totp`:
  - `--login` enrolls an active PA/OA account that has no secret;
  - `--list` is a preflight that lists such accounts without showing any secret.

  The operator runs it before rollout and whenever an OA is created or promoted through the API.
- **Login TOTP (frontend):** after the password, `LoginPage` shows a 6-digit code step for PA/OA, with Spanish UI text.
- **Destructive step-up:** 7 routes are added to `ROUTE_MFA` (D3):
  - the 5 `inv_stock.admin` routes that overwrite, reduce or delete stock;
  - `POST /movimientos/{id}/cancelar`;
  - `DELETE /equipos/{id}`.

  The 3 purely additive stock routes stay without step-up. The screens that call the 7 routes wrap them in the existing `useElevacion`.
- **HTTP hardening:** two pure ASGI middlewares in a new `app/http_security.py`, registered in `app/main.py` as the outermost layers:
  - security headers on every response, including the unhandled-exception `500`;
  - a request-body size guard: 1 MiB by default, 8 MiB on the three multi-line batch writes, and `413 PAYLOAD_TOO_LARGE` above that. This holds for streamed bodies with no `Content-Length` too.
- **Tests:**
  - login TOTP, confinement of pending sessions, and the death of the pending cookie after rotation;
  - step-up on the destructive routes;
  - SZ/TC cross-tenant and Unit isolation over real login;
  - security headers on `/`, `/api/v1/health` and an unhandled `500`;
  - the size guard, including a streamed body.
- **Repository:** a root `.gitignore` with root-anchored `/.env`, `/*.key` and `/*-key.pem`. `backend/` and `frontend/` already ignore their own `.env`, and tracked `.env.example` files are untouched.
- **No:** OpenAPI/contract change, tenant migration, new dependency, lockfile change, or change to stock logic or the ledger.

## 4. Out of scope
- In-app TOTP self-enrollment, QR rendering, WebAuthn/passkeys, recovery codes, SSO.
- MFA at login for SZ/TC; changes to TOTP limits, session lifetimes or the password throttle.
- Step-up on the additive stock routes (`carga-inicial` ×2, `sumar-cantidad`); see D3.
- Other headers (Permissions-Policy, COOP/COEP, CORP), CSP reporting endpoints, nonces.
- The audit's host and network items: dev firewall rules, taking the CA key offline, backups, router/Wi-Fi, dependency vulnerability scans. These are owner-executed operations, not code.
- Any change to inventory data, permissions matrix cells, catalog or ledger.

## 5. Risks
- **Admin lockout on rollout.** A PA/OA account with no secret can't log in once this ships. Mitigation [D2]:
  - run `enroll-admin-totp --list` and enroll every listed account;
  - repeat `--list` after the backend is stopped and before the migration;
  - roll out only when it is empty.

  `recover-admin` remains the path for a lost authenticator.
- **API-created OAs.** After rollout, a new or promoted OA can't log in until the host operator runs `enroll-admin-totp`. This is fail-closed and intended [D2], and the UI message explains it.
- **Operator friction.** An elevation lasts 5 minutes. Admins doing destructive stock work for longer than that will be asked for a code again; login itself counts as the first elevation [D1]. Any edit of an Inventario FO material (`PATCH /fibra/materiales/{id}`) asks for step-up, even one that touches only the description. The rule is per route, and the same request can overwrite stock and the unit value [D3].
- **CSP breaking the SPA.** If the built bundle needs a source the CSP doesn't allow, pages fail silently. Mitigation: a browser load of the staged LAN-mode build with zero CSP violations is a gate. The CSP is relaxed only by the minimum source observed, and that is recorded in `spec.md` (REQ-HTTP-003).
- **Size guard false positives.** A legitimate body above the limit would get 413. Current bodies are a few KB. The limits are named constants and easy to change in a follow-up.
- **Test ripple.** Real-login tests for PA/OA (`tests/helpers/authenticated.py`, about 10 files) must complete the login TOTP and pick up the rotated cookie. The shared helper changes once.
- **Schema gate.** Control migration `0002` is a schema change. Applying it to the operational `dms_control` is an owner gate, after a verified backup.

## 6. Owner decisions for Checkpoint AB
| # | Decision | Recommended | Rejected alternative |
|---|---|---|---|
| D1 | **Authentication and session transition** | See the list after this table. | A signed pre-MFA ticket cookie with no session row: no migration, but session validation is duplicated and the per-session failure counter moves elsewhere. An additive `mfa_required` response field: a contract change and a new frozen snapshot, though the role rule is already fixed. |
| D2 | **Host-local admin enrollment bootstrap** | The CLI `enroll-admin-totp` (`--list`, `--login`) runs only on the host with the control-owner URL. Login fails closed with `403 MFA_ENROLLMENT_REQUIRED` and no session. Rollout is gated on an empty `--list`, checked once more after the backend stops and before `0002`. | In-app enrollment on first login: trust on first use, so a stolen password could enroll the attacker's authenticator; it also needs a new endpoint, QR UI and a contract change. |
| D3 | **Destructive step-up coverage** | 7 routes; see the classification after this table. Final `ROUTE_MFA` = 6 existing + 7 = 13 routes. | All 8 `inv_stock.admin` routes: the 3 left out can only create or add stock and are fully audited. |

**D1 in full.** The pending state is the column `sessions.mfa_pending` (control migration `0002`).
- The migration revokes active PA/OA sessions.
- The pending session lives 300 s, counted from its creation, and is confined to verify and logout.
- No API contract change. The pending login returns the existing `AuthResponse` with `permissions: []`. The frontend shows the code step when `role ∈ {PA, OA}`. `/auth/me` on a pending session answers `401 MFA_LOGIN_REQUIRED`.
- **A valid login TOTP rotates the credential.** The pending session is revoked and a fresh active session is issued (new cookie, new CSRF binding read from `/auth/me`). The flag is therefore never updated in place, and the runtime role gets only SELECT/INSERT on it.
- **A valid login TOTP also opens the standard 5-minute elevation window** on the new session, so there is no second prompt right after login. This window needs your explicit approval.

**D3 classification.** Classified from the handlers and PL/pgSQL functions:

| Route | Behaviour | Step-up |
|---|---|---|
| `POST /ajustes/stock-almacen` | `fn_ajustar_stock_almacen` sets an absolute `nuevo_stock`, so it can reduce or replace the balance | **Yes** |
| `POST /fibra/ajuste` | `fn_ajustar_stock_fibra` sets an absolute `nuevo_stock` | **Yes** |
| `PATCH /fibra/materiales/{material_id}` | Edits catalog fields including `valor_unitario`; an optional `stock_actual` overwrites FO stock through `fn_ajustar_stock_fibra` | **Yes** |
| `DELETE /fibra/materiales/{material_id}` | Physically deletes the FO inventory row (`fn_eliminar_inventario_fibra`) | **Yes** |
| `POST /inventario/mover` | `fn_mover_material` debits the origin inventory | **Yes** |
| `POST /movimientos/{movimiento_id}/cancelar` | Cancels a movement | **Yes** |
| `DELETE /equipos/{equipo_id}` | Deletes a Unit | **Yes** |
| `POST /ajustes/carga-inicial` | `fn_cargar_stock_inicial` inserts a new row only; it rejects an existing row and a negative quantity | No |
| `POST /fibra/carga-inicial` | `fn_cargar_stock_inicial_fibra`: the same insert-only rule | No |
| `POST /inventario/sumar-cantidad` | `fn_sumar_cantidad` adds a quantity > 0 to an existing row; it is idempotent and audited | No |

**Implementation details (not owner decisions).**
- Size limits are module constants (1 MiB default; 8 MiB on `POST /movimientos`, `PATCH /movimientos/{movimiento_id}` and `POST /equipos/{equipo_id}/referencia`).
- The middleware code lives in `app/http_security.py` and is registered in `app/main.py`.
- HSTS is always sent; browsers ignore it over plain HTTP and for IP hosts.

**Execution governance.** This follows the multi-agent workflow in `tasks.md` §0:
- Pi coordinates and makes every git write;
- Codex executes the backend and test tasks;
- Claude executes the frontend tasks;
- an independent read-only verifier reviews each task.

Checkpoint AB authorizes T01–T08. It still stops at T03 (schema), and the owner gates T09 (integration) and T10 (operational rollout) stay outside it.
