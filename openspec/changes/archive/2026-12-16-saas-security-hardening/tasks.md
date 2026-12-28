# Tasks — saas-security-hardening: Admin Login TOTP, Destructive Step-Up, HTTP Hardening

**Change ID:** `saas-security-hardening` · **Status:** Checkpoint AB APPROVED 2026-12-16 (D1–D3) · T01–T08 done (verifier PASS) · Checkpoint C APPROVED 2026-12-16 · T09 done (promoted to `main` + `P2-Implementations`, pushed) · T10 done 2026-12-16 (operational rollout verified) · **Derived from:** `spec.md` v1.1 (24 REQ / 49 scenarios) and `plan.md`. This file adds no requirement.

## 0. Rules for every task
- **Roles (multi-agent workflow, `AGENTS.md` "Orchestration").**
  - **Pi (Coordinator):** dispatches each task, collects evidence, runs T08, and makes every git write, but only with owner authorization for commits, merges and pushes.
  - **Codex (executor, backend and tests):** T01, T02 backend part, T03, T04, T05, T07.
  - **Claude (executor, frontend):** T02 frontend part, T06.
  - **`verifier`:** independent and read-only, never the executor of the task it reviews. It returns PASS / FAIL / BLOCKED. A PASS is not owner approval.
  - Executors don't delegate; only Pi dispatches.
- **Verification evidence.**
  - The executor runs the task's targeted gate **once** and records the command, exit status and summary line in the task's evidence line.
  - The verifier reviews the diff against the spec and **reuses that evidence**. It re-runs a gate only when the evidence is missing, older than the diff it reviews, or inconsistent with it.
  - No pre-change baseline (`AGENTS.md`).
  - The full suites run once, sequentially, in T08, for the touched layers.
- **Authorization scope.**
  - Checkpoint AB authorizes T01–T08 as one batch, with the stops below.
  - T09 (integration in `P2-Test_Imp`) and T10 (operational rollout) are separate OWNER GATEs, outside that authorization.
- **Executor prohibitions.**
  - Stay within the task's file scope.
  - No new dependency, lockfile edit, or venv creation/deletion.
  - No access to `p2`, `dms_control`, `:5432` or `:8000`; tests use the private disposable cluster only.
  - No tenant migration; no edit to `backend/alembic/`, `hashrelation/`, archived OpenSpec changes, or anything under `/home/gerar/p2-local/`.
  - No real secret, TOTP seed, IP of the owner's network, firewall identifier or database role name in the repository.
- **Batch stops (`AGENTS.md`).** Hand back to the owner on:
  - T03 (schema/migration gate);
  - any OpenAPI diff;
  - any need for a dependency or for auth-policy changes beyond the approved spec;
  - an isolation test that exposes a real leak (T07);
  - a FAIL or BLOCKED verdict, or a failed gate;
  - before T09 and before T10 (OWNER GATEs).
- **Order.** T01 and T02 don't depend on the migration and run first. T03 is the schema stop. T04–T07 follow in order.
- **After each task:** update `MEMORY.md` (status, decisions, pitfalls) and this file's evidence line.

## 1. Tasks

### T01 — HTTP security headers, body-size guard, root `.gitignore` `[x]`
- **Evidence (2026-12-16, Codex):** Gate exit 0 — 75 passed in 48.46s (`test_saas_http_security.py`, `test_red_deploy_spa.py`, `test_cors.py`, `test_openapi_contract*.py`); `mypy app`: no issues in 121 source files. `git check-ignore` matches `.env`, `x.key`, `server-key.pem` via root `.gitignore:1-3`; `.env.example` files exit 1 (not ignored); `git ls-files -i -c --exclude-standard` empty; `hashrelation/` diff empty. First run failed on a missing `headers` key in the synthetic ASGI scope; fixed and re-verified (streaming preserves headers, no buffering, one `413`).
- **Executor:** Codex.
- **Files:**
  - New: `backend/app/http_security.py`, `backend/tests/test_saas_http_security.py`, `.gitignore` (repository root).
  - Edit: `backend/app/main.py` (two `add_middleware` calls at the end of the module).
- **Steps:**
  1. `SecurityHeadersMiddleware` (including the unhandled-`500` path) and `BodySizeLimitMiddleware` (including the streamed-body path), both pure ASGI (`plan.md` §6).
  2. Register them outermost in `main.py` (headers last, so it wraps the guard).
  3. Root `.gitignore` with anchored rules (`plan.md` §9).
  4. Tests HTTP-001.1–4, HTTP-002.1, HTTP-004.1–4; REPO-001.1 as a shell check.
- **Gate:**
  ```bash
  cd backend && .venv/bin/python -m pytest -q tests/test_saas_http_security.py tests/test_red_deploy_spa.py tests/test_cors.py tests/test_openapi_contract*.py && .venv/bin/python -m mypy app
  ```
  Then, at the repository root:
  ```bash
  git check-ignore -v .env x.key server-key.pem                  # each matched by the root .gitignore
  git check-ignore backend/.env.example frontend/.env.example   # exit 1 expected
  git ls-files -i -c --exclude-standard                         # empty
  git diff --stat -- hashrelation/                              # empty
  ```

### T02 — Step-up MFA on destructive routes `[x]`
- **Evidence (2026-12-16):**
  - Backend (Codex): gate exit 0 — 94 passed in 163.85s (`test_saas_stepup.py`, `test_rbac_matriz.py`, `test_permissions_matrix.py`); `mypy app`: no issues in 121 source files. `ROUTE_MFA` = 13 routes (6 existing + 7 destructive). STEP-001.1–4 verified on disposable PostgreSQL: non-elevated OA → `403 MFA_REQUIRED` with identical tenant fingerprints; elevated → success; 3 additive routes reachable without elevation.
  - Frontend (Claude): `pnpm vitest run SaasStepUp InventarioPorEquipos operadoresHooks` → 3 files / 24 passed; `pnpm lint` exit 0; `pnpm build` OK (coordinator-verified). `SaasStepUp.test.tsx` 10/10 (5 actions × verify once / cancel no-retry). Deviation accepted: 7 legacy page test files (`EstadoStockBadge`, `FibraOptica`, `FibraOpticaValorTotal`, `NomenclaturaTransf`, `OperadoresRapidosFlujo`, `Transferencias`, `TransferenciasMultiOrigen`) wrapped renders with `withAdminSession` — no assertions changed — because `useElevacion` requires a session (permitted by the task's "adapt only if they break"). Full-suite `pnpm test -- ...` runs all 101 files (filters ignored) and hit a load-related `App.test` timeout while Codex's pytest ran concurrently; `App.test` passes 10/10 alone — parallel-suite hazard, not a regression.
- **Executor:** Codex for steps 1–2 (backend); Claude for step 3 (frontend), after the backend part has its evidence.
- **Files:**
  - Edit: `backend/app/auth/permissions.py` (`ROUTE_MFA` + comment).
  - Edit (frontend, wrap with `useElevacion`): `frontend/src/pages/FibraOptica.tsx`, `frontend/src/hooks/useOperadorRapido.ts` and the dialog component that renders its Mover result, `frontend/src/pages/Transferencias.tsx`, `frontend/src/pages/InventarioPorEquipos.tsx`.
  - New: `backend/tests/test_saas_stepup.py`, `frontend/src/__tests__/SaasStepUp.test.tsx` (one file for the four screens).
- **Steps:**
  1. Add the 7 routes (REQ-STEP-001; 13 in `ROUTE_MFA` in total). The additive routes stay out (`proposal.md` §6, D3).
  2. Backend tests STEP-001.1–4, with DB fingerprints for no-change, and the additive routes reached without elevation. The `AuthContext` admin is non-elevated by expiring `elevated_until`; before T04 lands the helper doesn't elevate at login, so the tests stay valid after T04 too.
  3. Frontend wrapping and tests STEP-002.1.
- **Gate:**
  ```bash
  cd backend && .venv/bin/python -m pytest -q tests/test_saas_stepup.py tests/test_rbac_matriz.py tests/test_permissions_matrix.py && .venv/bin/python -m mypy app
  cd frontend && pnpm test -- SaasStepUp InventarioPorEquipos operadoresHooks && pnpm lint
  ```

### T03 — Control migration `0002` `[x]` — schema gate approved 2026-12-16
- **Evidence (2026-12-16, Codex; schema gate approved by owner):** Gate exit 0 — **217 passed** in 75.55s (`test_migracion_control.py`, `test_control_runtime_privileges.py`, `test_provisioning_cli.py`, `test_production_target_t26.py`, `test_provisioning_migrate.py`); `mypy app`: no issues in 121 source files; `hashrelation/` diff empty. Verified on disposable PostgreSQL only: control migration round trip (`0001`→`0002`→`0001`), selective revocation of live PA/OA sessions (SZ/TC kept), `sessions.mfa_pending` column privileges (SELECT/INSERT, no UPDATE), revision pins (`0002` accepted, `0001` refused). Coordinator-authorized bounded test-helper pin: `tests/helpers/entorno_aislado.py` `CONTROL_REVISION = "0002"`; `test_entorno_aislado.py` imports the constant. Also updated `tests/test_migraciones_tenants.py`, `tests/test_production_target_t26.py`, `tests/test_provisioning_cli.py`.
- **Executor:** Codex.
- **Precondition:** Checkpoint AB approval covers D1. Even so, hand back before applying the migration anywhere other than the disposable cluster (`AGENTS.md`: schema/migration stop).
- **Files:**
  - New: `backend/alembic_control/versions/0002_sessions_mfa_pending.py`.
  - Edit: `backend/app/provisioning/cli.py` (`EXPECTED_CONTROL_REVISION`, `_grant_control_runtime_access` column lists), `backend/app/provisioning/production_target.py` (`control_revision`), `backend/tests/test_migracion_control.py`, `backend/tests/test_control_runtime_privileges.py`, plus provisioning tests that pin `0001`.
- **Steps:**
  1. Write the migration (`plan.md` §2): column, admin-session revocation, runtime SELECT/INSERT column grants (no UPDATE), downgrade.
  2. Bump the revision constants.
  3. Add tests MFA-008.1, OPS-002.1–2, and the updated exact-privilege assertions.
- **Gate:**
  ```bash
  cd backend && .venv/bin/python -m pytest -q tests/test_migracion_control.py tests/test_control_runtime_privileges.py tests/test_provisioning_cli.py tests/test_production_target_t26.py tests/test_provisioning_migrate.py && .venv/bin/python -m mypy app
  ```
- **Stop:** report the migration diff and test evidence to the owner before T04.

### T04 — Backend login TOTP for PA/OA `[x]`
- **Evidence (2026-12-16, Codex):** Gate exit 0 — **313 passed** in 400.21s (incl. 47 `test_control_runtime_privileges.py` and 28 OpenAPI contract tests); `mypy app`: no issues in 121 source files; `hashrelation/` diff empty. Implemented: `sessions.mfa_pending` + 300 s pending check; `get_principal` pre-MFA confinement (route template normalized `/api/v1` like `authorize`); login branch (unenrolled PA/OA → `403 MFA_ENROLLMENT_REQUIRED` + audit, no session; enrolled → pending session); `verify_totp` session rotation via `create_session(previous_token=…)` + new cookie/CSRF + OA capability rebind; closed challenge revokes pending session; helper `authenticate()`/`elevate()` adopts rotated cookie and refreshes CSRF from `/auth/me`. Coordinator-authorized bounded fix: `app/auth/throttle.py` excludes `mfa_not_enrolled` denials from the password-login failure count (keeps REQ-MFA-004's unchanged throttle while REQ-MFA-006 audits the refusal). Adapted real-login tests: `test_auth_http.py`, `test_users_permissions_t18.py`, `test_platform_audit_t19.py`, `test_organization_lifecycle_t21a.py`, `test_unit_scope_t17.py`, `test_rbac_matriz.py`, `test_control_runtime_privileges.py` (all listed in the task). No OpenAPI contract change.
- **Executor:** Codex.
- **Files:**
  - Edit: `backend/app/auth/sessions.py`, `backend/app/auth/permissions.py` (`PRE_MFA_ROUTES`, `ADMIN_ROLES`), `backend/app/auth/errors.py`, `backend/app/auth/principal.py`, `backend/app/auth/router.py`, `backend/app/auth/totp.py`, `backend/tests/helpers/authenticated.py`.
  - New: `backend/tests/test_saas_mfa_login.py`.
  - Adapt only where a real-login admin test breaks because of the new step: `test_auth_http.py`, `test_users_permissions_t18.py`, `test_platform_audit_t19.py`, `test_organization_lifecycle_t21a.py`, `test_unit_scope_t17.py`, `test_rbac_matriz.py`, `test_permissions_matrix.py`, `test_control_runtime_privileges.py`, `test_red_deploy_launcher.py`. Each adaptation is listed in the evidence line.
- **Steps:**
  1. Pending flag in sessions plus the 300 s check (`plan.md` §3).
  2. Confinement in `get_principal`.
  3. Login branch: unenrolled → 403; enrolled → pending.
  4. Session rotation on login TOTP:
     - `verify_totp` revokes the pending session through `create_session(previous_token=…)` and elevates the new one;
     - `totp_verify` sets the new `p2_session` cookie and binds the OA capability cookie to the new token;
     - a closed challenge revokes the pending session.
  5. Helper `authenticate()`/`elevate()` adopts the rotated cookie and refreshes CSRF from `/auth/me` (`plan.md` §3).
  6. Tests MFA-001.1–2, 002.1–4, 003.1–3, 004.1–2, 005.1, 006.1, 007.1.
- **Gate:**
  ```bash
  cd backend && .venv/bin/python -m pytest -q tests/test_saas_mfa_login.py tests/test_auth_http.py tests/test_auth_primitives.py tests/test_totp_primitives.py tests/test_rbac_matriz.py tests/test_permissions_matrix.py tests/test_users_permissions_t18.py tests/test_platform_audit_t19.py tests/test_organization_lifecycle_t21a.py tests/test_unit_scope_t17.py tests/test_saas_stepup.py tests/test_openapi_contract*.py && .venv/bin/python -m mypy app
  ```
  Also run `git diff --stat -- hashrelation/` (must be empty).
- **Stop condition:** any change to the live OpenAPI export → STOP (contract).

### T05 — CLI enrollment bootstrap `[x]`
- **Evidence (2026-12-16, Codex):** Gate exit 0 — **20 passed** in 35.25s (`test_provisioning_cli.py`); `mypy app`: no issues in 121 source files; `hashrelation/` diff empty. `enroll-admin-totp` requires exactly one mode (`--list` | `--login <login>`, optional `--control-url`): `--list` prints only `ROLE login` rows for active PA/OA accounts awaiting enrollment and exits 1 when any are listed, silent exit 0 when empty; `--login` requires typed-login confirmation, displays the secret once, verifies a TOTP code, stores encrypted secret + accepted step, revokes sessions, and records the `enroll-admin-totp` audit event in one transaction. Works on control revisions 0001 and 0002 without a revision check. ENR-001.1–4, ENR-002.1 verified on disposable PostgreSQL.
- **Executor:** Codex.
- **Files:**
  - Edit: `backend/app/provisioning/cli.py` (`enroll_admin_totp` + subcommand), `backend/tests/test_provisioning_cli.py`.
- **Steps:**
  1. Implement `--list` and `--login` (`plan.md` §4).
  2. Add tests ENR-001.1–4 and ENR-002.1, including "no secret in output except the one-time display" and "no revision check".
- **Gate:**
  ```bash
  cd backend && .venv/bin/python -m pytest -q tests/test_provisioning_cli.py && .venv/bin/python -m mypy app
  ```

### T06 — Frontend login TOTP step `[x]`
- **Evidence (2026-12-16, Claude; owner accepted deviation):** Gate exit 0 — `pnpm vitest run src/pages/__tests__/LoginPage.test.tsx src/auth/__tests__` → 3 files / **60 passed**; `pnpm lint` clean; `pnpm build` OK. Flow: PA/OA login → `mfa_pendiente` (login token kept, no user); `completarMfa` = `POST /auth/totp/verify` with login CSRF → new session generation → `GET /auth/me` (adopts rotated cookie + new CSRF) → authenticated; `cancelarMfa` = `POST /auth/logout`. Spanish 6-digit code step in `LoginPage` (reuses existing card; `inputMode=numeric`, `autocomplete=one-time-code`); error mapping per plan §7 (`MFA_FAILED` → "Código incorrecto"; `429 MFA_CHALLENGE_CLOSED`/`MFA_THROTTLED` → back to password form; `401 MFA_LOGIN_REQUIRED`/`SESSION_INVALID` → password form; `403 MFA_ENROLLMENT_REQUIRED` → server message). `services/api.ts` unchanged. Tests MFA-009.1–4 + throttle/expiry/reload paths in `LoginPage.test.tsx` (+11) and `AuthProvider.test.tsx` (+12); mutation-checked. Accepted deviation: `completarMfa`/`cancelarMfa` remain required on the auth context, with 9 lines of no-op context stubs added to three out-of-scope test files (`src/test/adminHarness.tsx`, `src/layouts/__tests__/MainLayout.test.tsx`, `src/pages/__tests__/Metricas.test.tsx`); no assertions changed.
- **Executor:** Claude.
- **Files:**
  - Edit: `frontend/src/auth/AuthProvider.tsx`, `frontend/src/auth/authContext.ts`, `frontend/src/pages/LoginPage.tsx`, and possibly `frontend/src/services/api.ts` (only if the CSRF token from a pending login must be stored through a different call).
  - Tests: `frontend/src/pages/__tests__/LoginPage.test.tsx`, `frontend/src/auth/__tests__/`.
- **Steps:**
  1. Pending-MFA state, `completarMfa` and `cancelarMfa` (`plan.md` §7). After verification, take the CSRF token from `GET /auth/me`, because the login one died with the pending session.
  2. Spanish code step and error mapping.
  3. Tests MFA-009.1–4.
- **Gate:**
  ```bash
  cd frontend && pnpm test -- LoginPage auth && pnpm lint && pnpm build
  ```

### T07 — SZ/TC isolation tests `[x]`
- **Evidence (2026-12-16, Codex):** `cd backend && .venv/bin/python -m pytest -q tests/test_saas_isolation.py` exit 0 — **4 passed** in 9.59s on disposable PostgreSQL. ISO-001.1 (SZ) / ISO-001.2 (TC): seeded A and B with distinct Unit and material markers and a B-only Unit ID; A markers returned for lists/inventory/reports; B-only Unit detail and consumption denied; B fingerprint unchanged; connection observer saw only A tenant DB. ISO-002.1 (SZ): assigned U1 only; U2 detail/inventory/follow-ups/activities/reference/explicit report → 403; lists/reports show only U1. ISO-002.2 (TC): same read restrictions plus U2 consumption/activity POSTs → 403 with fingerprint confirming stock/follow-up/ledger rows unchanged. No real cross-tenant or cross-Unit access found. `hashrelation/` diff empty.
- **Executor:** Codex.
- **Files:**
  - New: `backend/tests/test_saas_isolation.py`. Test-only; no app code.
- **Steps:**
  1. Seed the A/B world and the U1/U2 world through the `AuthContext` helpers.
  2. Add tests ISO-001.1–2 and ISO-002.1–2 (`plan.md` §8).
- **Gate:**
  ```bash
  cd backend && .venv/bin/python -m pytest -q tests/test_saas_isolation.py
  ```
- **Stop condition:** a failing assertion caused by real cross-tenant or cross-Unit access → STOP with evidence (security defect; no fix inside this batch).

### T08 — Staged validation and full regression `[x]`
- **Evidence (2026-12-16, Pi Coordinator + Codex/Claude support):**
  - **Frontend build:** `pnpm build` exit 0 (`index-D8hR94iK.js`, 361.46 kB); Option A `zodConfig.ts` (`z.config({ jitless: true })`) imported first in `main.tsx` so the config applies before any schema module loads.
  - **Staging stack** (disposable PostgreSQL `127.0.0.1:55432` + LAN launcher `https://127.0.0.1:18443` with staging CA, `P2_ENV=production`, disposable DBs only): smoke with `curl --cacert` ALL PASS —
    - all five security headers on `/` and `/api/v1/health`;
    - OA login `200` → `/auth/me` `401 MFA_LOGIN_REQUIRED` → TOTP verify `200` (session rotated) → `/auth/me` `200` → old pending cookie `401 SESSION_INVALID`;
    - SZ login password-only `200` on `/auth/me`;
    - destructive route without elevation `403 MFA_REQUIRED`;
    - oversized body `413 PAYLOAD_TOO_LARGE` for both `Content-Length` (1,048,577 B) and chunked (`Transfer-Encoding: chunked`, no Content-Length).
  - **Browser CSP (HTTP-003.1, Playwright + Chromium 156):** before Option A, 2 Zod `script-src` `eval` probes; after Option A: `consoleCsp []`, `browserCsp []`, `cdpIssues []`, `cdpSecurityLog []`, `pageErrors []`, `apiErrors []`; walks OA 10 sidebar pages + SZ 6 pages, all rendered 200. Strict CSP retained unchanged.
  - **Full sequential regression (once):** backend `pytest tests/` **1785 passed** in 1650.41s (0:27:30; 0 failures — the pre-existing `test_s06_metricas::test_metricas_volumen` passed this run); `sql_tests/` **50 passed** in 2.66s; `mypy app` no issues in 121 source files; frontend `pnpm test` 101 files / **1105 passed** (one load-sensitive `LoginPage` timing flake in the first run — passes alone 21/21 — green on immediate re-run); `pnpm lint` 0; `pnpm build` 0. Reference deltas vs red-deploy T04: backend 1,721→1,785 (+64 new/adapted), sql_tests 50, frontend 1,073→1,105 (+32).
  - **T08-discovered test-only fixes (all accepted, no production code):** `tests/helpers/authenticated.py` per-account TOTP lock for concurrent same-account logins (`test_RF_007_E10...` replay failure); `tests/test_preflight_p2_cutover_t26.py` unexpected-revision pin `0002`→`0003` (T03 revision bump); `tests/test_saas_stepup.py` deactivates leaked extra GENERAL sections (`conftest.clean_db` does not truncate `secciones`) so `mover` resolves a unique GENERAL section in full-suite order; `T31Corrections.test.tsx`/`T31Regression.test.tsx` adapted for T06 login TOTP.
  - **Diff checks:** `git diff -- hashrelation/` empty (28 OpenAPI contract tests passed in the backend run); no lockfile/`pyproject.toml`/`package.json` diff; secret scan clean (no owner LAN IP, firewall GUID, DB role name, or staging credential); file inventory limited to the T01–T07 planned files plus the accepted deviations; staging stopped, ports 18443/55432 released, scratch credentials removed; `:5432`/`:8000`/`p2`/`dms_control` untouched.
  - **Next:** independent read-only `verifier` diff review over the whole change (D8). PASS required before T09 is proposed.
- **Executor:** Pi (Coordinator). Codex or Claude may run the backend or frontend suites on Pi's dispatch.
- **Files:** none (evidence only, recorded in this file and `MEMORY.md`). Scratch artifacts stay in the session scratchpad.
- **Steps:**
  1. `pnpm build`.
  2. Bring up the disposable cluster on `:55432` and the LAN launcher on `127.0.0.1:18443` with the staging CA (`plan.md` §10).
  3. Smoke test with `curl --cacert`:
     - headers on `/` and `/api/v1/health`;
     - OA login → `401 MFA_LOGIN_REQUIRED` on `/auth/me` → verify → new cookie → `/auth/me 200`; the old cookie → `401`;
     - SZ login → `200`;
     - destructive route without elevation → `403 MFA_REQUIRED`;
     - oversized body → `413`, both with `Content-Length` and chunked.
  4. Browser CSP check HTTP-003.1. If a violation appears, apply the minimal relaxation and record it in `spec.md` REQ-HTTP-003 before continuing.
  5. Full sequential regression, run once:
     - backend `pytest tests/`;
     - `sql_tests`;
     - mypy;
     - `pnpm test`, `pnpm lint`, `pnpm build`.

     **Reference evidence only, not a pass criterion:** the last recorded counts (red-deploy T04, `19ed2b9`) were backend 1,721 passed plus 1 pre-existing in-suite failure, `sql_tests` 50, and frontend 1,073. New counts are recorded next to them, and the difference is explained by the tests this change adds or adapts.
  6. Diff checks:
     - contract suites, with `git diff -- hashrelation/` empty (OPS-001.1);
     - no lockfile, `pyproject.toml` or `package.json` in the diff (OPS-003.1);
     - secret scan;
     - `git diff --stat` limited to the files listed in T01–T07.
- **Gate:**
  - no new failure (REQ-OPS-004); any failure is a documented pre-existing one, named in the evidence (today `test_s06_metricas::test_metricas_volumen`);
  - smoke and browser evidence recorded;
  - `:5432`/`:8000`/`p2`/`dms_control` untouched.
- **Then:** the `verifier` runs an independent end-to-end diff review over the whole change, reusing the T01–T08 evidence. PASS is required before T09 is proposed.

### T09 — Integration in `P2-Test_Imp` `[x]` — OWNER GATE (Checkpoint C, approved 2026-12-16)
- **Evidence (2026-12-16, owner-authorized):** commit `409e45b` on `feat/saas-security-hardening` (63 files: T01–T08 + verifier Low fixes + OpenSpec artifacts); `P2-Test_Imp` merge `e9fe59f` (tree identical; `uv sync --locked --extra dev` no-op, `P2-Test_Imp` venv resolves its own `app`). Targeted gates in `P2-Test_Imp`: HTTP/SPA/CORS/contract **75 passed** (57.43s); step-up/MFA login/isolation/RBAC matrices/runtime privileges **160 passed** (228.05s); control migration/provisioning/preflight **245 passed** (114.74s); `mypy app` 121 clean; `hashrelation/` diff empty; frontend `SaasStepUp`+`LoginPage`+`auth` **70 passed**, `pnpm lint` 0, `pnpm build` 0. Pushed: `origin feat/saas-security-hardening` (`409e45b`), `origin P2-Test_Imp` (`e9fe59f`). Promoted after Checkpoint C: `main` merge `a7c34e5` (tree identical), `P2-Implementations` fast-forwarded to `main`, both pushed. T10 remains a separate owner gate; no operational DB touched.
- **Not covered by Checkpoint AB.** It needs separate owner authorization for: commit on `feat/saas-security-hardening`, merge into `P2-Test_Imp`, push.
- **Steps:**
  1. Merge, then `uv sync --locked --extra dev` (a no-op is expected).
  2. Targeted gates from T01–T07 plus the control migration test, using that worktree's own venv.
  3. Report.
- **Stop:** hand back for Checkpoint C. After approval, promote to `P2-Implementations` and `main`.

### T10 — Operational rollout `[x]` — OWNER GATE (done 2026-12-16)
- **Evidence (2026-12-16, owner-executed with Coordinator support):**
  - **Backup + restore check:** `/home/gerar/p2-backups/saas-pre0002-20261217T051638Z/` (dir `700`, files `600`): `p2_pre_0002.dump` 349,473 B sha256 `4c5a06d1076dc9a47a08bd3cd0bc86b6cb5b504ca3069566b43cb70a0966649d` (432 TOC entries; restored to disposable PG 18 cluster — counts match operational `0033|41|107|1949|176|150`); `dms_control_pre_0002.dump` 102,134 B sha256 `952a2312ca4db2385eb267a80c3b1db21b85eab292b886daf9cbe71a9e9f8e0d` (90 TOC entries; restored to disposable cluster — `alembic_version=0001`, accounts 10, organizations 1, security_audit 369, sessions 96, provisioning_requests 0, account_permissions 0, account_admin_key 1 — match operational). Inventory in `BACKUP.txt`.
  - **Enrollment preflight:** `enroll-admin-totp --list` exit 0, empty before shutdown and re-checked empty after stop; only OA `admin.dms` exists (active, already enrolled); no PA accounts. No enrollment needed (owner did not run `--login`).
  - **Control migration:** `alembic -c alembic_control.ini upgrade head` `0001 → 0002` run by the owner as `postgres` (sudo, peer auth via socket; `MIGRATION_EXIT=0`; alembic logged `Running upgrade 0001 -> 0002, Add pending MFA to control sessions and revoke unrevoked admin sessions`).
  - **Post-migration verification (read-only):** `sessions.mfa_pending` boolean NOT NULL DEFAULT false present; `dms_control_rt` column privileges SELECT ✅, INSERT ✅, UPDATE ❌; live PA/OA sessions 0; revocation precise — 16 live OA sessions revoked at `2026-12-16 23:27:01` (TC's 30 sessions were already revoked 2026-11-17, untouched). `alembic_version` table is not readable by the runtime role (no grant; version confirmed by migration log + schema delta).
  - **Backend start:** `/home/gerar/P2/backend/.venv/bin/python -B /home/gerar/p2-local/start_backend.py` → pid 580810 on `127.0.0.1:8000` (main @ `58e78f6`); `GET /api/v1/health` `200 {"status":"ok"}` with all 5 security headers.
  - **Smoke test (10/10 PASS, OA only via `--app-totp`; no operational data mutation):** OA login pending (`role=OA, permissions=[], mfa_enrolled=true`); pending `/auth/me` → `401 MFA_LOGIN_REQUIRED`; TOTP verify → `200`, session rotated, `ttl_seconds=300`; active `/auth/me` → `200` elevated; old pending cookie → `401 SESSION_INVALID`; elevation expired on the smoke session only → `POST /ajustes/stock-almacen` → `403 MFA_REQUIRED`; re-verify TOTP → `200`; same route with nonexistent `material_id` → `404 BUSINESS_RULE_VIOLATION` (MFA passed, no data change); logout `204`. **TC non-admin password-only check skipped** (`--oa-only`): the current `tecnico01` password is not available; password-only non-admin login is covered by automated T04/T07 and the T08 staging smoke.
  - **Notes/pitfalls:** `p2-local/credentials.json` is stale (`admin.dms` password changed after 2026-11-17; its `admin_totp_seed` no longer matches `accounts.totp_secret_enc` — verified by decrypting with the persistent MFA key; use the owner's authenticator). Owner-side migration needed a `/tmp` code copy (no `.env` there) and temporary `o+x` on `/home/gerar` + `/home/gerar/.local/share` because `dms_control` is owned by `postgres` and `.env` is `600`-owned by `gerar`.
- **Steps:** the procedure in `plan.md` §4.1:
  1. backup and restore check;
  2. `enroll-admin-totp --list`, then enroll every listed admin, until the list is empty;
  3. stop the backend;
  4. **run `enroll-admin-totp --list` again**; enroll anyone it lists and continue only when it exits `0`;
  5. upgrade `dms_control` to `0002`;
  6. start the backend;
  7. smoke test (OA with TOTP, SZ with password only, destructive action asks for TOTP).
- **Rollback:** `plan.md` §4.1, "Rollback" (previous `main` + downgrade the control DB to `0001`; no tenant DB change).
- **Evidence:** recorded in `MEMORY.md`. Manual evidence is justified (operational host, real authenticators).

## 2. Traceability (scenario → task)
| Scenario | Task | Evidence |
|---|---|---|
| MFA-001.1–2, MFA-002.1–4, MFA-003.1–3, MFA-004.1–2, MFA-005.1, MFA-006.1, MFA-007.1 | T04 | `test_saas_mfa_login.py` |
| MFA-008.1 | T03 | `test_migracion_control.py` |
| MFA-009.1–4 | T06 | `LoginPage.test.tsx`, `auth/__tests__/` |
| ENR-001.1–4, ENR-002.1 | T05 (T10 applied) | `test_provisioning_cli.py`; rollout evidence |
| STEP-001.1–4 | T02 | `test_saas_stepup.py` |
| STEP-002.1 | T02 | `SaasStepUp.test.tsx` |
| HTTP-001.1–4, HTTP-002.1, HTTP-004.1–4 | T01 | `test_saas_http_security.py` |
| HTTP-003.1 | T08 | staged browser check |
| ISO-001.1–2, ISO-002.1–2 | T07 | `test_saas_isolation.py` |
| REPO-001.1 | T01 | `git check-ignore` / `git ls-files` output |
| OPS-001.1 | T04, T08 | contract suites, `hashrelation/` diff |
| OPS-002.1–2 | T03 (T10 applied) | migration and revision tests; rollout evidence |
| OPS-003.1 | T08 | diff file list |
| OPS-004.1 | T08 (+T09) | full regression |

All 49 scenarios are traced.
