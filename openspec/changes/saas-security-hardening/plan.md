# Plan — saas-security-hardening: Admin Login TOTP, Destructive Step-Up, HTTP Hardening

**Change ID:** `saas-security-hardening` · **Derived from:** `spec.md` v1.1 · **Status:** Checkpoint AB APPROVED 2026-12-16 (D1–D3); T01–T08 complete (verifier PASS); T09/T10 pending owner gates.

## 1. Login flow (D1, D2)
```
PA/OA:  POST /auth/login ──valid password──▶ session(mfa_pending=true, 300 s)  → AuthResponse{permissions: [], csrf_token}
          │  every other route → 401 MFA_LOGIN_REQUIRED      (get_principal, before authorize/tenant)
          ├─ POST /auth/totp/verify ok   → pending session revoked; NEW session (new cookie, new CSRF, 5-min elevation)
          │                                → GET /auth/me (returns the new csrf_token) → app; old cookie → 401 SESSION_INVALID
          ├─ 5 bad codes                 → 429 MFA_CHALLENGE_CLOSED + session revoked → password again
          └─ POST /auth/logout           → 204
        no TOTP secret → 403 MFA_ENROLLMENT_REQUIRED, no session (host operator runs enroll-admin-totp)
SZ/TC:  POST /auth/login ──valid password──▶ active session (unchanged)
```

## 2. Control migration `0002` (T03, schema gate)
**New file:** `backend/alembic_control/versions/0002_sessions_mfa_pending.py`.
- **Upgrade:**
  1. `ALTER TABLE sessions ADD COLUMN mfa_pending boolean NOT NULL DEFAULT false`.
  2. Revoke live admin sessions (REQ-MFA-008):
     ```sql
     UPDATE sessions s SET revoked_at = now()
       FROM accounts a
      WHERE s.account_id = a.id AND a.role IN ('PA','OA') AND s.revoked_at IS NULL;
     ```
  3. Column grants for the control runtime role, using the same `config.attributes["control_runtime_role"]` mechanism as `0001`: `GRANT SELECT (mfa_pending), INSERT (mfa_pending) ON sessions`. There is no UPDATE grant: the flag is never changed in place, because a completed login TOTP issues a new row (§3).
- **Downgrade:** `ALTER TABLE sessions DROP COLUMN mfa_pending`. Revoked sessions stay revoked; that is harmless, users just log in again.
- **Revision constants:** set `EXPECTED_CONTROL_REVISION = "0002"` in `app/provisioning/cli.py` and set `control_revision="0002"` in `app/provisioning/production_target.py`.
- **Fresh installs:** `cli._grant_control_runtime_access` adds `mfa_pending` to its `sessions` SELECT and INSERT column lists.
- **No `expires_at` or `mfa_pending` UPDATE grant is needed.** The 300 s pending limit is checked against `created_at` (§3), so the runtime role gains read and insert on one column only.
- **Tests:**
  - `tests/test_migracion_control.py`: head `0002`; upgrade/downgrade; MFA-008.1 seeds live PA/OA/SZ/TC sessions at `0001`, then upgrades.
  - `tests/test_control_runtime_privileges.py`: updated to the new exact privilege set.
  - Provisioning revision tests: `0002` accepted, `0001` refused (OPS-002.2).

## 3. Backend login TOTP (T04)
- **`app/auth/sessions.py`:**
  - `create_session(..., mfa_pending: bool = False)` inserts the flag.
  - `SessionPrincipal` gains `mfa_pending: bool`.
  - `validate_session` selects `s.mfa_pending`. When it is true and `now > created_at + MFA_LOGIN_PENDING_SECONDS` (module constant `300`), validation raises the existing `SESSION_INVALID` (REQ-MFA-005).
- **`app/auth/permissions.py`:** new `PRE_MFA_ROUTES = {("POST", "/api/v1/auth/totp/verify"), ("POST", "/api/v1/auth/logout")}` and `ADMIN_ROLES = {ROLE_PA, ROLE_OA}`.
- **`app/auth/errors.py`:**
  - `MfaLoginRequiredError`: 401, `MFA_LOGIN_REQUIRED`, Spanish message "Verificación TOTP requerida".
  - `MfaEnrollmentRequiredError`: 403, `MFA_ENROLLMENT_REQUIRED`, "La cuenta requiere configurar TOTP; contacte al administrador del servidor".

  Both subclass `AuthenticationError`, so the existing handler renders the standard envelope.
- **`app/auth/principal.py::get_principal`:**
  - Right after `validate_session` and the CSRF/Origin check, and before `load_principal_fields`: if `session.mfa_pending` and `(method, route.path)` is not in `PRE_MFA_ROUTES`, raise `MfaLoginRequiredError`.
  - The route template comes from `request.scope["route"]`, the same way `authorize` reads it.
  - This is the single identity dependency, so the check covers `/auth/me`, every `authorize`-guarded router, and any future route that needs a principal. No tenant resolver is reached (REQ-MFA-002).
- **`app/auth/router.py::login`:**
  - After `load_principal_fields`, when `account.role in ADMIN_ROLES`:
    - if `fields.mfa_enrolled` is false: write a `SecurityEventKind.AUTHENTICATION` denial (`reason: "mfa_not_enrolled"`), commit, and raise `MfaEnrollmentRequiredError` with no session created (REQ-MFA-006);
    - otherwise: `create_session(..., mfa_pending=True)`, and the response uses `permissions=[]` (REQ-MFA-001, D2).
  - SZ/TC follow today's path untouched (REQ-MFA-007).
- **`app/auth/totp.py::verify_totp`:** session rotation on login TOTP (REQ-MFA-003, D1).
  - Throttle checks, code matching and the `totp_last_step` replay guard run unchanged, on the pending session.
  - On success, when the session is pending, call the existing `create_session(control, account_id, persistent=principal.persistent, previous_token=session_token, now=current)` in the same transaction.
    - That revokes the pending row and inserts a fresh row (`mfa_pending` defaults to `false`), with a new token and a new CSRF hash.
    - It writes the `session` audit event with `rotated: true`.
  - The existing `UPDATE sessions SET elevated_until = …, totp_failures = 0` then targets the **new** token, so the new session carries the 5-minute elevation.
  - `MfaElevation` gains `issued: IssuedSession | None`, which is set only when the session rotated.
  - A non-pending session (ordinary step-up) follows today's path with no rotation.
  - In `_register_failure`, when the challenge closes and the session is pending, also set `revoked_at = now()` in the same transaction (REQ-MFA-004).
  - Throttle constants and logic stay unchanged. The runtime role needs no new grant for any of this (INSERT on the existing columns, UPDATE on `revoked_at`/`elevated_until`/`totp_failures`).
- **`app/auth/router.py::totp_verify`:**
  - When `elevation.issued` is set, the response also sets `p2_session` to the new token with `session_cookie(issued.token, persistent=issued.persistent, secure=…)`.
  - The OA capability cookie is issued for the **new** token.
  - The response body (`TotpVerifyResponse`) is unchanged.
  - The new CSRF token is not returned here. The client gets it from `GET /auth/me`, which already rotates and returns `csrf_token`. The pending session's CSRF token dies with that session.
- **Contract:** no schema, path or field changes (OPS-001). The two new error codes travel in the existing error envelope.
- **Shared test helper `tests/helpers/authenticated.py`:**
  - `authenticate()`, for PA/OA, also posts a current TOTP code to `/auth/totp/verify`. It then adopts the rotated `p2_session` cookie, refreshes the CSRF token from `GET /auth/me`, and records that the session is elevated.
  - `elevate()` returns immediately while that elevation is still valid. This avoids a same-step replay right after login.
  - Tests that need a non-elevated admin expire the elevation through the existing owner-connection fixture (`UPDATE sessions SET elevated_until = now() - interval '1 s'`).
- **Tests (new `tests/test_saas_mfa_login.py`):**
  - MFA-001.1–2;
  - MFA-002.1–4, with the existing tenant-access spy;
  - MFA-003.1–3, where 003.3 replays the old pending cookie and CSRF token on `/auth/me`, `/equipos`, `totp/verify` and `logout`;
  - MFA-004.1–2;
  - MFA-005.1, a unit test with `now`;
  - MFA-006.1, MFA-007.1.

## 4. Enrollment bootstrap (T05, D2)
**`app/provisioning/cli.py`:** new function `enroll_admin_totp(*, login | list_only, control_url, io, os_user, now, totp_secret_factory)` and its argparse subcommand.
- **`--list` (REQ-ENR-002):** a read-only `SELECT login, role FROM accounts WHERE role IN ('PA','OA') AND active AND totp_secret_enc IS NULL ORDER BY role, login`. It prints `role login` lines and nothing else; the exit code is `1` if any row is found, `0` if none.
- **`--login` (REQ-ENR-001):** mirrors `recover-admin` without replacing the password:
  1. Validate the login and look up the account. It must be PA/OA, active, with `password_hash IS NOT NULL` and `totp_secret_enc IS NULL`; otherwise `_deny` with a reason (`admin_not_found`, `inactive`, `already_enrolled`).
  2. Typed login confirmation.
  3. `_enroll_totp`: the secret is shown once and confirmed by a code.
  4. In one transaction, `SELECT … FOR UPDATE`, re-check that the secret is still `NULL`, revoke every unrevoked session of the account, then `UPDATE accounts SET totp_secret_enc, totp_last_step, updated_at`. The column-level `WHERE totp_secret_enc IS NULL` guard makes a race safe.
  5. Write an `identity` audit event with `action = "enroll-admin-totp"`, `totp_enrolled: true` and the number of revoked sessions.
- **Security properties:**
  - It runs only on the host, with the control-owner URL, like the other admin CLI commands.
  - There's no HTTP surface and no trust-on-first-use: whoever holds a stolen password can't enroll an authenticator.
  - The secret never touches logs, the audit log or the DB in clear.
- **Tests (`tests/test_provisioning_cli.py`, extended):** ENR-001.1–4, ENR-002.1, using the CLI's existing `CliIO` fakes and `totp_secret_factory`.

### 4.1 Bootstrap and rollout procedure (operational; T10, owner-executed)
This order guarantees no admin is locked out:
1. **Backup** `dms_control` (and `p2`, as routine) with the existing backup script. Verify that the dump restores on a disposable cluster.
2. **Check out the new code without starting it.** The old backend keeps running. Run `enroll-admin-totp --list` against the control DB.
   - For each listed account, enroll it with `enroll-admin-totp --login <login>`, sitting with the account's owner so they scan the secret into their authenticator app.
   - Repeat `--list` until it prints nothing (exit `0`).
   - `enroll-admin-totp` only touches columns that exist at `0001` (`accounts`, `sessions.revoked_at`) and does not check the control revision, so it works before and after `0002`.
3. **Stop the running backend.** From here no OA can be created or promoted through the API.
4. **Run `enroll-admin-totp --list` again** before migrating. This closes the race where an admin was created or promoted through the API between step 2 and the shutdown. If it lists anyone, enroll them now. Continue only when it exits `0`.
5. **Upgrade the control DB** to `0002` (control migration runner). The upgrade revokes any remaining admin sessions.
6. **Start the backend** (loopback or LAN launcher, unchanged). Smoke test:
   - one OA logs in with password + TOTP;
   - one SZ logs in with the password only;
   - the OA does a destructive action after its elevation expires and is asked for TOTP.
7. **Afterwards:** whenever an OA is created via `POST /usuarios` or promoted via `PATCH /usuarios/{id}`, the host operator runs `enroll-admin-totp --login` before that person's first login. Until then the login answers `MFA_ENROLLMENT_REQUIRED`, which is safe.
8. **Lost authenticator:** use the existing `recover-admin`, which replaces password + TOTP and revokes sessions.

**Rollback:**
- Stop the backend, check out the previous `main` and downgrade the control DB to `0001`. The column is dropped; revoked sessions only mean another login.
- Enrolled TOTP secrets stay valid and are used for step-up, as before.
- No tenant DB change is involved.

## 5. Destructive step-up (T02, D3)
- **`app/auth/permissions.py`:**
  - Add the 7 routes of REQ-STEP-001 to `ROUTE_MFA` (13 in total), and fix its stale comment.
  - The additive routes `POST /ajustes/carga-inicial`, `POST /fibra/carga-inicial` and `POST /inventario/sumar-cantidad` stay out; the classification is in `proposal.md` §6 (D3).
  - `authorize` already enforces `ROUTE_MFA` after the permission check, so `app/security.py` needs no change.
- **Backend tests (new `tests/test_saas_stepup.py`, `AuthContext` helper, real login):**
  - STEP-001.1–4: for each route, a non-elevated OA gets `403 MFA_REQUIRED`, with a DB fingerprint (stock, valuation, ledger, movement state, Unit row) unchanged; an elevated OA reaches the handler.
  - An exact-set assertion on `ROUTE_MFA`, plus a non-elevated OA reaching the three additive routes.
  - `tests/test_rbac_matriz.py` already branches on `ROUTE_MFA` and is re-run unchanged. Adapt only if it hard-codes the old set.
- **Frontend:** wrap the destructive calls in `useElevacion().ejecutar(...)` and render its `dialogo`, exactly as `Usuarios.tsx` does:
  - `pages/FibraOptica.tsx`: material edit (`updateFibraMaterial`) and delete (`eliminarFibraMaterial`);
  - `hooks/useOperadorRapido.ts`, and the dialog component that renders its result: the Mover path only (used from Sección General and Inventario FO), while `+Cantidad` stays unwrapped;
  - `pages/Transferencias.tsx`: cancelar;
  - `pages/InventarioPorEquipos.tsx`: delete Unit.

  `ElevacionCancelada` is swallowed with no toast. `POST /ajustes/stock-almacen` and `POST /fibra/ajuste` have no UI caller (`ajustarStockFibra` is defined but unused) and need nothing.
- **Frontend tests:** new `src/__tests__/SaasStepUp.test.tsx`, one case per screen: `403 MFA_REQUIRED` → dialog → verify → exactly one retry; cancel → no retry (STEP-002.1). Existing page tests that mock these calls are re-run and adapted only if they break.

## 6. HTTP hardening (T01)
**New `backend/app/http_security.py`** (pure ASGI, no new dependency):
- **`SecurityHeadersMiddleware(app)`:**
  - For `scope["type"] == "http"`, wraps `send`. On `http.response.start`, appends each of the five headers from REQ-HTTP-001 (`MutableHeaders(scope=message)`) unless the response already has it.
  - Other scope types pass through. Body messages are forwarded untouched, so streaming is kept.
  - **Unhandled `500` (REQ-HTTP-001, HTTP-001.4).** Starlette builds the stack as `ServerErrorMiddleware → user middlewares → ExceptionMiddleware → router`, so the server-error `500` is sent outside any `add_middleware` layer. The middleware therefore wraps the inner call in `try/except Exception`:
    - if no `http.response.start` has gone out yet, it sends `500 Internal Server Error` (`text/plain`, the same body Starlette's default sends) with the five headers through the `send` it was given, then re-raises;
    - `ServerErrorMiddleware` then sees the response as started, sends nothing more, and re-raises to the server, so the traceback is still logged;
    - if the response had already started, the headers are already on it and it only re-raises.
- **`BodySizeLimitMiddleware(app, default_limit=1 MiB, overrides={...bulk routes: 8 MiB})`:**
  - **Limit selection:** by method plus raw path. The three bulk templates (`POST /api/v1/movimientos`, `PATCH /api/v1/movimientos/{movimiento_id}`, `POST /api/v1/equipos/{equipo_id}/referencia`) are compiled once, with each `{param}` matching one path segment. Every other request gets the default.
  - **Declared length:** if `Content-Length` is present and above the limit, or isn't a valid integer, it sends `413` right away without calling the app.
  - **Streamed body (no `Content-Length`, HTTP-004.2):** the guard wraps `receive` and counts `http.request` body bytes; it never buffers them. It cannot raise from `receive`: FastAPI 0.159.1 (`fastapi/routing.py`) turns any exception raised while it parses a body into `400 There was an error parsing the body`. Instead, once the count passes the limit:
    1. the wrapped `receive` stops delivering body bytes and returns `{"type": "http.disconnect"}`, so Starlette raises `ClientDisconnect` inside the app and no handler runs;
    2. from then on, the wrapped `send` discards whatever the inner stack sends (the 400 from FastAPI, or nothing), and the guard also swallows any exception the inner stack raises after the overflow (for example from the trace `BaseHTTPMiddleware`);
    3. when the inner app returns, the guard sends the `413` itself through the real `send`, so the client gets exactly one response.

    FastAPI reads the body before it resolves dependencies, so authentication doesn't run either.
  - **No overflow:** request and response messages pass through untouched, so responses are never buffered.
  - **`413` body:** `{"error": {"code": "PAYLOAD_TOO_LARGE", "message": "El cuerpo de la solicitud excede el tamaño permitido", "coordinates": null}}`, built locally with the same shape as `app/errors.py`. It goes out through the headers middleware, so it carries the five headers.
- **`app/main.py`:** at the end of the module, after the `@app.middleware("http")` trace middleware is declared, call `app.add_middleware(BodySizeLimitMiddleware, …)` and then `app.add_middleware(SecurityHeadersMiddleware)`.
  - Starlette makes the last one added the outermost, so the order is headers → size guard → trace → CORS → app.
  - Every response, including the guard's `413`, CORS preflights and the SPA mount, gets the headers.
- **CSP (REQ-HTTP-003):**
  - The built `index.html` loads only `/assets/*.js` and `/assets/*.css` from the same origin, with no inline script or style.
  - React `style={}` props are applied through the CSSOM, which `style-src 'self'` doesn't block.
  - XLSX downloads use `blob:` object URLs for an `<a download>` navigation, which no listed directive governs.
  - The staged browser check in T08 confirms all of this. Any relaxation is recorded in `spec.md` REQ-HTTP-003 first.
- **HSTS:** sent on every response. Browsers ignore it over plain HTTP (loopback development) and for IP-address hosts, so development is unaffected.
- **Tests (new `tests/test_saas_http_security.py`):**
  - HTTP-001.1–3, using a tmp dist fixture like `test_red_deploy_spa.py` for `/`.
  - HTTP-001.4: a fixture appends a test-only route that raises `RuntimeError` to `app.router` and removes it afterwards. The test calls it through `httpx.ASGITransport(app=app, raise_app_exceptions=False)` and asserts `500` plus the five headers.
  - HTTP-002.1: middleware-stack introspection plus one XLSX report download.
  - HTTP-004.1–4, with a spy dependency proving that the handler and authentication don't run on `413`. HTTP-004.2 sends an async-generator body through `ASGITransport`, which streams it chunked with no `Content-Length`, and asserts `413` with the envelope (not `400`) and the five headers.

## 7. Frontend login step (T06, D2)
- **`src/auth/AuthProvider.tsx` / `authContext.ts`:**
  - `login()` keeps the `AuthResponse`. When `role` is `PA` or `OA`, it stores the response's `csrf_token` (the existing in-memory mechanism in `services/api.ts`) and sets a `pendienteMfa` state instead of `user`.
  - New `completarMfa(code)`: calls the existing `verificarTotp` (`services/usuarios.ts`), then `getMe()`, and only then sets `user`.
  - `cancelarMfa()` calls `logout`.
- **`src/pages/LoginPage.tsx`:**
  - While `pendienteMfa`, it renders a second step: the label "Código de verificación (6 dígitos)", a numeric input (`inputMode="numeric"`, `autoComplete="one-time-code"`, `maxLength=6`), and the buttons "Verificar" and "Cancelar".
  - Error mapping, in Spanish:
    - `MFA_CHALLENGE_CLOSED` / `MFA_THROTTLED` → "Demasiados intentos; espere e inicie sesión de nuevo", and back to the password form;
    - a wrong code → "Código incorrecto", stays on the code step;
    - `MFA_ENROLLMENT_REQUIRED` on login → the server message.
  - A `401 MFA_LOGIN_REQUIRED` or `SESSION_INVALID` (pending session expired) goes back to the password form.
- **Page reload while pending:** `GET /auth/me` answers `401 MFA_LOGIN_REQUIRED`, so the existing unauthenticated path shows the password form. The pending session dies within 300 s.
- **Tests:** in `src/pages/__tests__/LoginPage.test.tsx` and `src/auth/__tests__/`, covering MFA-009.1–4. Zod or types are only needed if a new response type appears; none does.

## 8. Isolation tests (T07)
New `tests/test_saas_isolation.py`, using `tests/helpers/authenticated.py` (two organizations `a`/`b`, real login, existing tenant-access spy, `assign_unit`, `grant`):
- **ISO-001.1–2:** seed distinct marker Units and materials in A and B, including a Unit id present only in B.
  - An SZ and a TC of A list Units, inventory and reports, and probe the B-only id and a consumption post on it.
  - Assert that only A's markers come back, the probe is denied, B's fingerprint is unchanged, and the spy shows only A's database.
- **ISO-002.1–2:** an SZ and a TC assigned to U1 only. U2's detail, inventory, follow-ups, activities and reference return `403`; the lists and reports show U1 only; the TC's consumption/activity posts on U2 are `403` with U2's fingerprint unchanged.
- **Overlap:** `test_aislamiento_tenants.py` and `test_unit_scope_t17.py` stay as they are. This file adds the real-login SZ/TC proof the audit flagged as untested and doesn't duplicate their fixtures.
- **Behaviour on failure:** if a test fails because of an actual isolation bug, that is a STOP: hand back with evidence, don't fix it inside this batch.

## 9. Repository hygiene (T01)
- **Root `.gitignore`:** anchored to the repository root (REQ-REPO-001):
  ```
  /.env
  /*.key
  /*-key.pem
  ```
- **Subfolders:** `backend/.gitignore` and `frontend/.gitignore` already ignore their own `.env`, and `deploy/lan/.gitignore` covers the LAN deployment's files, so subfolders need no root rule.
- **Checks:**
  - `git ls-files -i -c --exclude-standard` is empty (verified at `19ed2b9`: no tracked file matches);
  - the tracked `backend/.env.example` and `frontend/.env.example` are not matched.

## 10. Staged validation and regression (T08), integration (T09), rollout (T10)
- **T08:** use the isolated staging recipe in `MEMORY.md` (disposable cluster on `:55432`), with the LAN launcher on `127.0.0.1:18443` and the staging CA. Operational `:5432`/`:8000`/`p2`/`dms_control` are never touched.
  - Smoke test with `curl --cacert`:
    - all five headers on `/` and `/api/v1/health`;
    - OA login → `401` on `/auth/me` → verify → `/auth/me 200`;
    - SZ login → `200`;
    - `413` on an oversized body.
  - Browser check (HTTP-003.1): load the SPA, log in as OA (TOTP) and as SZ, and open every sidebar page with no CSP violation in the console. Use Playwright only if a browser binary is already installed (no new tooling); otherwise it's a manual check by the Coordinator or owner, with justification.
  - Full sequential regression, run **once** here and nowhere else:
    - backend `pytest tests/`;
    - `sql_tests` (a control migration changed);
    - mypy;
    - `pnpm test`, `pnpm lint`, `pnpm build`.
  - Reference counts from the last recorded run are kept in `tasks.md` T08; they are evidence, not a requirement (REQ-OPS-004).
  - Diff checks:
    - contract suites, with `git diff -- hashrelation/` empty;
    - secret scan of the diff;
    - `git diff --stat` limited to the planned files.
- **T09 (OWNER GATE, Checkpoint C):** merge into `P2-Test_Imp`, run `uv sync --locked` (a no-op is expected), and run the targeted gates plus the control migration test there. After approval, promote to `P2-Implementations` + `main`.
- **T10 (OWNER GATE):** the operational rollout of §4.1, executed by the owner with Coordinator support.

## 11. Requirement → task map
| Task | Requirements |
|---|---|
| T01 | HTTP-001, HTTP-002, HTTP-004, REPO-001 |
| T02 | STEP-001, STEP-002 |
| T03 | MFA-008, OPS-002 |
| T04 | MFA-001..007, OPS-001 |
| T05 | ENR-001, ENR-002 |
| T06 | MFA-009 |
| T07 | ISO-001, ISO-002 |
| T08 | HTTP-003, OPS-001, OPS-003, OPS-004 (and re-runs every scenario) |
| T09 | OPS-004 (integration worktree) |
| T10 | OPS-002 (operational gate), ENR-002 (preflight applied) |

## 12. Rejected alternatives
- **In-app self-enrollment on first login** (D2): a stolen password could register the attacker's authenticator (trust on first use). It also needs a new endpoint, QR UI and a contract change.
- **Pre-MFA ticket cookie without a session row** (D1): avoids the migration, but duplicates session validation and moves the per-session TOTP failure counter elsewhere.
- **Additive `mfa_required` response field** (D1): it's explicit, but it's a contract change and needs a new frozen snapshot, while the role rule is already deterministic.
- **Clearing `mfa_pending` in place instead of rotating** (D1): a token observed before MFA completion would become a full session. Rotation costs one row and one cookie, and removes the need for an UPDATE grant.
- **Step-up on all 8 `inv_stock.admin` routes** (D3): the two `carga-inicial` routes and `sumar-cantidad` can only create or add stock, and each is audited by PostgreSQL. Gating them adds operator friction with no destructive surface.
- **A size guard that raises from `receive`:** FastAPI converts the exception into a `400` body-parse error, so the client would never see the `413`.
- **Wrapping the app outside `ServerErrorMiddleware`** (overriding `build_middleware_stack` or exporting a wrapped ASGI app): it fixes the `500` headers too, but changes the `app` object that tests and launchers import. Catching in the header middleware is local and enough.
- **`BaseHTTPMiddleware` for headers:** excluded by request. It also buffers responses and interacts badly with streaming and background tasks.
- **Configurable size limits (`P2_*` settings):** these would be new configuration surface with no current need.
