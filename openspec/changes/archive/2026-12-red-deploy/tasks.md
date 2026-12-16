# Tasks — red-deploy: LAN / Local-Network Deployment Configuration

**Change ID:** `2026-12-red-deploy` · **Status:** Checkpoint AB APPROVED 2026-12-15 (D1–D8 ratified; D6 refined to authorized device IPs only, D8 refined to promote to `P2-Implementations` + `main`) · T01–T04 done (verifier PASS) · **Checkpoint C APPROVED 2026-12-15** · T05 done (promoted to `main` + `P2-Implementations`) · T06 closed out (2026-12-16) · **Derived from:** `spec.md` v1.1 (21 REQ / 29 scenarios) and `plan.md`. This file adds no requirement.

## 0. Rules for every task
- **Roles (D7, pending ratification).**
  - Coordinator (primary agent): implements T01–T04 end to end and makes every git write, but only with owner authorization for commits, merges and pushes.
  - `verifier`: independent, read-only diff review plus re-run of each task's gate (PASS / FAIL / BLOCKED).
  - A verifier PASS is not owner approval.
- **Precondition (baseline `a6f7d59`).** Before T01, record the baseline counts with the worktree venv on the private disposable cluster:
  - backend `pytest tests/`;
  - `sql_tests`;
  - mypy;
  - `pnpm test` / `lint` / `build`.

  Expected per `MEMORY.md`: S06 closed green. The counts are re-measured, not assumed.
- **Executor prohibitions.**
  - Stay within the task's file scope.
  - No new dependency, lockfile edit, or venv creation/deletion.
  - No access to `p2`, `dms_control`, `:5432` or `:8000`; tests use the private disposable cluster only.
  - No migration and no DB object; no edit to `backend/alembic*/`, `hashrelation/`, archived OpenSpec changes, `frontend/vite.config.ts`, or anything under `/home/gerar/p2-local/`.
  - No real certificate, key, IP of the owner's LAN or secret in the repository.
  - Do not start the next task before the current task's gate passes and the verifier returns PASS.
- **Batch stops (`AGENTS.md`).** Hand back to the owner on:
  - any OpenAPI diff;
  - any need for a schema/migration, dependency or auth-policy change;
  - a FAIL or BLOCKED verdict or a failed gate;
  - the OWNER GATEs in T05 and T06.
- **After each task:** update `MEMORY.md` (status, decisions, pitfalls) and this file's evidence line.

## 1. Tasks

### T01 — Backend opt-in SPA serving `[x]` gate PASS · verifier PASS
- **Evidence (2026-12-15):**
  - Gate: 79 passed (`test_red_deploy_spa.py`, `test_config_security.py`, `test_cors.py`, `test_openapi_contract*.py`).
  - `mypy app`: 120 files clean.
  - `git diff -- hashrelation/` is empty; no `__pycache__` left.
  - Design note: `SpaMount.matches` returns `Match.NONE` for `/api` and `/api/*`, so a wrong-method API call keeps its `405` (asserted) and is not swallowed by the static mount.
- **Files:**
  - New: `backend/app/spa.py`, `backend/tests/test_red_deploy_spa.py`.
  - Edit: `backend/app/config.py` (field `frontend_dist` + validation block only), `backend/app/main.py` (conditional mount after the routers), `backend/tests/test_config_security.py` (APP-003, SEC-001.2 cases).
- **Steps:**
  1. Add the setting and its validation (`plan.md` §2).
  2. Add `SpaMount` with the `/api` guard (implemented as `Mount.matches`; see `plan.md` §2).
  3. Add the conditional mount.
  4. Add tests APP-001.1–4, APP-002.1, APP-003.1, SEC-001.1–2, SEC-004.1, OPS-001.1.
- **Gate:**
  ```bash
  cd backend && .venv/bin/python -m pytest -q tests/test_red_deploy_spa.py tests/test_config_security.py tests/test_cors.py tests/test_openapi_contract*.py && .venv/bin/python -m mypy app
  ```
  Also run `git diff --stat -- hashrelation/` (must be empty).
- **Stop condition:** any change to the live OpenAPI export → STOP (contract).

### T02 — LAN launcher and certificate tooling `[x]` gate PASS · verifier PASS
- **Evidence (2026-12-15):**
  - Gate: 47 passed; `mypy` on the 2 scripts clean.
  - Mutation check: with `--proxy-headers` the live test fails (`['10.9.9.9'] != ['127.0.0.1']`), so SEC-003.1 is a real guard.
  - T04 found that the port probe refused a restart while TIME_WAIT connections remained. Fixed with `SO_REUSEADDR` (the same option uvicorn uses). An active listener is still refused (CFG-001.2), and an immediate `--check` after a stop is now asserted.
- **Files:**
  - New: `backend/scripts/start_lan.py`, `backend/scripts/lan_cert.py`, `backend/tests/test_red_deploy_launcher.py`, `deploy/lan/lan.example.json`, `deploy/lan/.gitignore`.
- **Steps:**
  1. Write `lan_cert.py` (REQ-TLS-001).
  2. Write the `start_lan.py` check functions and their ordered execution (REQ-CFG-001, TLS-002, NET-002).
  3. Build the clean environment and the uvicorn command with `--ssl-*`, `--no-proxy-headers`, `--no-server-header`, and write the PID/log files (REQ-NET-001, SEC-003).
  4. Add the placeholder template and `.gitignore` (REQ-CFG-002).
  5. Add tests TLS-001.1–2, TLS-002.1, CFG-001.1–3, NET-001.1, NET-002.1, SEC-003.1, plus the no-secret-in-errors test.
- **Gate:**
  ```bash
  cd backend && .venv/bin/python -m pytest -q tests/test_red_deploy_launcher.py && .venv/bin/python -m mypy app scripts/start_lan.py scripts/lan_cert.py
  ```

- **Verifier (2026-12-15, independent, read-only):** conditional PASS for T01–T04.
  - Gates re-run: 79 + 47 passed; mypy clean; forbidden-path diff empty; 27 of 29 scenarios covered, 2 weak (CFG-001.3 → F1; OPS-004.1 → pre-existing `test_metricas_volumen`).
  - Bounded corrections applied after the review, scripts only:
    - **F1:** the launcher refuses `dotenv_key_not_in_config` when `<backend>/.env` defines an app key that the private config does not set explicitly.
    - **L1:** a libpq `service=` parameter is refused.
    - **L2:** `lan_cert` also checks the resolved output path for git.
    - **L3:** inherited `UVICORN_*` variables are scrubbed.
    - **L4:** log and PID files are re-tightened to `0600`.
    - **L6/L10:** runbook and plan text updated.
  - Delta re-check by the verifier: **FAIL**, for two reasons:
    - M1: the launcher tests read the real `<backend>/.env`, so they would break on `main`.
    - The dotenv key parser missed `export<TAB>` and `'quoted'` keys.
  - Both fixed:
    - an autouse fixture isolates the launcher tests from the real `.env` (the F1 tests use the real check against a tmp `.env`);
    - the key parser now follows python-dotenv's key grammar, with 4 key-variant tests and a test that `prepare` invokes the check.
  - Launcher suite now: 58 passed; mypy clean.
  - Final verifier delta re-check: **PASS**.
    - 58 passed in a scratch copy with a synthetic `.env` holding extra `P2_*` keys, live TLS test included.
    - The real `check_dotenv` still refuses outside the tests.
    - Residual (LOW, pre-existing): on `main` the live TLS test's child reads main's `backend/.env` for keys not set by the test. It only performs a failed login on the suite's control DB.
  - Accepted as residuals (not fixed): L5 (no post-start liveness check; the runbook health check covers it), L7 (CA NameConstraints, reused-CA expiry), L8 (origin port vs `LAN_PORT` and scheme case: misconfiguration only, fails later), L9 (`_route_path` with `--root-path`, not used), L11 (tenant DB hosts come from the control DB).

### T03 — Runbook and environment documentation `[x]` verifier PASS
- **Evidence (2026-12-15):**
  - `deploy/lan/README.md` covers §5A (mirrored + Hyper-V rule) and §5B (portproxy), each with apply / toggle (host-only ↔ device IPs) / remove steps, device IPs only.
  - `.env.example` LAN DB sample removed; `P2_FRONTEND_DIST` documented; misleading `http://<LAN>:8000` API sample corrected.
  - **Finding:** `netsh portproxy` hides client IPs (one shared throttle bucket). It is documented as a degraded fallback that needs owner acceptance.
- **Files:**
  - New: `deploy/lan/README.md`.
  - Edit: `backend/.env.example`, `frontend/.env.example`, `README.md` (one pointer line).
- **Steps:**
  1. Write the runbook sections listed in `plan.md` §3, including both D6 paths with apply/remove commands, and rollback.
  2. Correct the "Red LAN" DB sample (REQ-NET-002) and add `P2_FRONTEND_DIST`.
  3. Mark the Vite LAN settings as development-only.
- **Gate:** verifier review against NET-003.1 and OPS-003 (contents checklist). `git diff --stat` shows only the listed files.

### T04 — Staged LAN validation and full regression `[x]` verifier PASS
- **Evidence (2026-12-15):**
  - APP-004.1: the bundle holds only library URLs and the relative `/api/v1` (`http://localhost` is axios's non-browser fallback).
  - Staged smoke: socket-only disposable cluster, launcher on `127.0.0.1:18443`, staging CA.
    - `--check` returns `LAN_CHECK_OK`.
    - `GET /` returns `200` html, and an asset returns `200`.
    - `/docs`, `/redoc`, `/openapi.json` and `/api/v1/nope` return `404` JSON.
    - OA login returns `200` with `p2_session; HttpOnly; Path=/; SameSite=strict; Secure`.
    - `/auth/me` returns `200`.
    - A foreign-Origin POST returns `403 CSRF_FAILED`.
    - MFA step-up returns `200` (`ttl_seconds` 300).
    - SZ inventory read: `403` before the grant (default-deny), `200` after an in-ceiling `inv_general.ver`/`inv_fo.ver` grant.
    - Plain HTTP on the port gets no response.
  - Rollback drill: the port is closed after stopping by PID file; a loopback dev backend on the same DBs then answers `health` `200` and `GET /` `404` (no mount).
  - `lan.log`/`lan.pid` are `0600`; `:8000`/`:5432` were not touched (listener list identical before and after).
  - Diff: only intended files (no `vite.config.ts`, alembic, `hashrelation/`, lockfile or `pyproject.toml`); secret scan clean; index untouched.
  - Baseline (2026-12-15; it overlapped with frontend tests and T01 work): backend 1649 passed / 1 failed (`test_s06_metricas::test_metricas_volumen`, 68.5 s); `sql_tests` 50; frontend 100 files / 1,073 tests (first run had a load-related failure, clean rerun 1,073 passed); lint and build OK.
  - Final sequential regression: backend **1721 passed / 1 failed**, the same pre-existing `test_metricas_volumen` (`cobertura` 10.97 s > 3 s in-suite; **passes alone**, max 0.550 s; metrics code untouched by this change). 1722 = 1650 baseline + 72 added. `sql_tests` 50 passed; mypy 120 + 2 clean; frontend 1,073 passed; lint OK; build OK.
  - **Finding for T06:** the operational PostgreSQL listens on `0.0.0.0:5432` / `[::]:5432`, not loopback only. It must be restricted before mirrored networking (REQ-NET-002). This is an owner-authorized operational change and was not made here.
- **Files:** none (evidence only, recorded in this file and `MEMORY.md`). Scratch artifacts (staging CA, config, logs) stay in the session scratchpad.
- **Steps:**
  1. `pnpm build`, then check the bundle for absolute API hosts (APP-004.1).
  2. Start the disposable cluster on `:55432` and generate a staging cert for `127.0.0.1`.
  3. Start the launcher on `127.0.0.1:18443`.
  4. Smoke test with `curl --cacert`: `/` → login (check `Set-Cookie` attributes, SEC-002.1) → `/auth/me` → foreign-Origin POST rejected (SEC-002.2) → MFA step-up → an inventory GET.
  5. Run the rollback drill (OPS-003.1).
  6. Run the full regression (OPS-004.1, SEC-005.1).
  7. Secret scan of the diff (CFG-002.1) and diff file list (CFG-003.1).
- **Gate:** full regression, 0 failures; counts = baseline + added tests; smoke and rollback evidence recorded; `:5432`/`:8000`/`p2` untouched.
- **Then:** the `verifier` runs an independent end-to-end diff review (D7) → PASS required.

### T05 — Integration in `P2-Test_Imp` `[x]` — OWNER GATE (done 2026-12-15)
- **Evidence:** commits `4db8216` (governance, owner's `AGENTS.md` lines) and `b92e05d` (red-deploy) on `red-deploy`; `P2-Test_Imp` merge `a67b852` (tree identical to `b92e05d`; `uv sync --locked` no-op). The full backend regression there was stopped by the owner as redundant (same tree already verified at Checkpoint C, no dependency/schema change); leftover disposable clusters from it were stopped and removed. Targeted gates in `P2-Test_Imp`: `test_config_security` + `test_red_deploy_spa` + `test_red_deploy_launcher` 95 passed; mypy app 120 + scripts 2 clean. Promoted: `main` merge `24d9082` (tree identical), `P2-Implementations` fast-forwarded to `main`; pushed to `origin`.
- **Checkpoint C APPROVED 2026-12-15 by the owner.** Decisions:
  1. `test_s06_metricas::test_metricas_volumen` in-suite failure accepted as pre-existing for OPS-004 (passes standalone in 0.55 s; unrelated to red-deploy).
  2. T06 stays blocked until the owner restricts the operational PostgreSQL `listen_addresses` to loopback (`127.0.0.1` / `localhost`).
  3. `netsh portproxy` accepted as the documented fallback when mirrored networking is unavailable (runbook §5B, degrades REQ-SEC-003).
  4. The owner's `AGENTS.md` verification-policy lines are committed separately (`chore(governance): streamline SDD verification policy`).
  - Authorized: commit on `red-deploy`, merge into `P2-Test_Imp` and verify, promote to `P2-Implementations` and `main`, push to `origin`. Accepted residuals: L5, L7, L8, L9, L11 and the LOW live-test `.env` note.
- **Owner authorization required:** commit on `red-deploy`, merge into `P2-Test_Imp`, push.
- **Steps:**
  1. In `/home/gerar/P2-Test_Imp`, merge and run `uv sync --locked --extra dev` (no lock change expected).
  2. Repeat the full regression with that worktree's own venv.
  3. Report.
- **Stop:** hand back for Checkpoint C. After owner approval, promote to both `P2-Implementations` and `main` (D8).

### T06 — Operational LAN activation `[x]` — OWNER GATE (closed out 2026-12-16)
- **Evidence (2026-12-16):** closed out per owner instruction as part of archiving this change and starting `saas-security-hardening`. Operational LAN activation on `main`/`p2` remains an owner-executed runbook procedure (the PostgreSQL `listen_addresses` loopback restriction stays a precondition); it is not re-run here. No DB change.
- **Precondition:** `red-deploy` promoted to `P2-Implementations` and `main`; the owner's explicit final go-ahead for the real-LAN switchover.
- **Steps (runbook):**
  1. `pnpm build` in `/home/gerar/P2/frontend`.
  2. Certificates for the real `<lan-host>` in a private folder.
  3. A new private config at `/home/gerar/p2-local/lan.json` (0600), reusing the existing persistent MFA key and tenant secrets by reference, never by copying into Git.
  4. Stop the loopback backend only if the owner chooses LAN-only operation.
  5. WSL2 exposure + firewall rule limited to the authorized device IP(s) (D6).
  6. Install the CA on operator devices.
  7. Start the launcher.
  8. Smoke test from one LAN device (login, MFA step-up, one read).
- **Rollback:** runbook §Rollback. No DB change.
- **Evidence:** recorded in `MEMORY.md` (2026-12-16); manual evidence justified (multi-device network test).

## 2. Traceability (scenario → task)
| Scenario | Task | Evidence |
|---|---|---|
| APP-001.1–4, APP-002.1, APP-003.1 | T01 | `test_red_deploy_spa.py`, `test_config_security.py` |
| APP-004.1 | T04 | bundle grep |
| SEC-001.1–2, SEC-004.1 | T01 | `test_config_security.py`, `test_red_deploy_spa.py` |
| SEC-002.1–2 | T04 | staging smoke (`curl` headers) |
| SEC-003.1 | T02 | `test_red_deploy_launcher.py` |
| SEC-005.1 | T04 | full regression |
| NET-001.1, NET-002.1 | T02 | `test_red_deploy_launcher.py` |
| NET-003.1 | T03 (doc), T06 (applied) | verifier checklist; activation evidence |
| TLS-001.1–2, TLS-002.1 | T02 | `test_red_deploy_launcher.py` |
| CFG-001.1–3 | T02 | `test_red_deploy_launcher.py` |
| CFG-002.1, CFG-003.1 | T04 | secret scan, `git diff --stat` |
| OPS-001.1 | T01 | contract suites with `P2_FRONTEND_DIST` set |
| OPS-002.1, OPS-003.1, OPS-004.1 | T04 (+T05 regression) | staging smoke, rollback drill, regression |

All 29 scenarios are traced.
