# Spec — red-deploy: LAN / Local-Network Deployment Configuration

**Change ID:** `2026-12-red-deploy` · **Branch:** `red-deploy` (from `P2-Implementations` `a6f7d59`) · **Version:** v1.1 (2026-12-15) · **Status:** Checkpoint AB APPROVED 2026-12-15 (D1–D8 ratified; D6 refined to authorized device IPs only, D8 refined to promote to `P2-Implementations` + `main`)
**Governance:** `docs/constitution.md` (v3), `AGENTS.md`. Identity/tenant/MFA/RBAC baseline: archived S01 change `2026-11-s01-identidad-tenant-rbac/` (unchanged by this change).
**Companions:** `proposal.md`, `EARS.md` (derived), `plan.md`, `tasks.md`. This file is canonical; if `EARS.md` differs, this file prevails.

Decision tags `[D#]` refer to the owner decisions in `proposal.md` §6. Checkpoint AB ratified all of them; D6 and D8 carry the owner's refinements.

## 1. Purpose
Let operators on the same local network (LAN) use DMS-TELECOM from their own devices over HTTPS. The backend serves the built frontend from the same origin. Security, data and contract invariants stay exactly as they are today.

## 2. Glossary
- **LAN mode:** the backend process started by the LAN launcher (§4.5) with `P2_ENV=production`, TLS, and a non-loopback bind address.
- **Public origin:** `https://<lan-host>:<lan-port>`, the only origin operators' browsers use in LAN mode (`<lan-host>` is the fixed LAN IP or local DNS name [D3]; `<lan-port>` defaults to `8443` [D4]).
- **Dist directory:** the output of `pnpm build` (`frontend/dist/`, containing `index.html`).
- **Private LAN config:** a JSON file outside the repository (mode `0600`, owned by the operator, not a symlink). It holds the LAN mode environment and the paths to the certificate and key.
- **Local dev mode:** today's workflow (Vite `:5173` → backend `127.0.0.1:8000`, `P2_ENV=development`). It is unchanged.

## 3. Scope
**In:** backend same-origin serving of the dist directory (opt-in), a fail-closed LAN launcher, local CA/server certificate tooling, a template for the private configuration, a LAN runbook (including WSL2 host exposure and firewall), environment-example corrections, and tests.
**Out:** see `proposal.md` §4.

## 4. Requirements

### 4.1 APP — same-origin frontend serving

### Requirement: REQ-APP-001 Opt-in SPA serving
WHEN `P2_FRONTEND_DIST` is set to a directory containing `index.html`, THE SYSTEM SHALL serve that directory's files at `/` (with `GET /` returning `index.html`), and every `/api/...` path SHALL be resolved only by the API routers. [D1]

#### Scenario: APP-001.1 — root serves the SPA
- GIVEN `P2_FRONTEND_DIST` points to a dist directory
- WHEN a client sends `GET /`
- THEN the response is `200` with `content-type: text/html` and the bytes of `index.html`

#### Scenario: APP-001.2 — hashed asset served
- GIVEN the dist directory contains `assets/index-abc.js`
- WHEN a client sends `GET /assets/index-abc.js`
- THEN the response is `200` with a JavaScript content type

#### Scenario: APP-001.3 — unknown API path is never the SPA
- GIVEN SPA serving is enabled
- WHEN a client sends `GET /api/v1/does-not-exist`
- THEN the response is `404` with a JSON body, never `index.html`

#### Scenario: APP-001.4 — no traversal outside the dist directory
- GIVEN SPA serving is enabled
- WHEN a client requests `/../backend/.env`, `/%2e%2e/...` or any path that resolves outside the dist directory
- THEN the response is `404` and no file outside the dist directory is read

### Requirement: REQ-APP-002 Default unchanged
WHEN `P2_FRONTEND_DIST` is unset, THE SYSTEM SHALL mount no static route and behave exactly as at `a6f7d59`.

#### Scenario: APP-002.1 — no mount by default
- GIVEN `P2_FRONTEND_DIST` is unset
- WHEN a client sends `GET /`
- THEN the response is `404`, as at `a6f7d59`

### Requirement: REQ-APP-003 Fail-closed dist validation
IF `P2_FRONTEND_DIST` is set but is not an existing directory containing a regular-file `index.html`, THEN THE SYSTEM SHALL refuse to start with a `ConfigError` whose message contains no secret.

#### Scenario: APP-003.1 — missing index.html
- GIVEN `P2_FRONTEND_DIST=/tmp/empty-dir`
- WHEN the settings are validated
- THEN `ConfigError` is raised and the app does not start

### Requirement: REQ-APP-004 Relative API base
THE SYSTEM SHALL build the frontend for LAN mode with the existing relative `VITE_API_BASE_URL=/api/v1` default, without frontend source changes.

#### Scenario: APP-004.1 — bundle contains no absolute API host
- GIVEN `pnpm build` with the default environment
- WHEN the built bundle is searched for `http://` / `https://` API hosts
- THEN only the relative `/api/v1` base is used

### 4.2 SEC — security invariants in LAN mode

### Requirement: REQ-SEC-001 HTTPS-only outside loopback (unchanged rule)
THE SYSTEM SHALL keep `_secure_cookies_possible` / `validate_settings` unchanged, so LAN mode starts only with `P2_ENV=production` and `ALLOWED_ORIGINS` containing only `https://` public origins. [D5]

#### Scenario: SEC-001.1 — HTTP LAN origin refused
- GIVEN `P2_ENV=production` and `ALLOWED_ORIGINS=http://192.0.2.75:8443`
- WHEN the settings are validated
- THEN `ConfigError` is raised (existing behaviour, re-asserted)

#### Scenario: SEC-001.2 — HTTPS LAN origin accepted
- GIVEN `P2_ENV=production`, a valid MFA key and `ALLOWED_ORIGINS=https://192.0.2.75:8443`
- WHEN the settings are validated
- THEN startup proceeds

### Requirement: REQ-SEC-002 Session cookie attributes
WHEN a login succeeds in LAN mode, THE SYSTEM SHALL issue `p2_session` with `Secure`, `HttpOnly`, `SameSite=Strict` and `Path=/`, and non-GET requests SHALL still require `X-CSRF-Token` plus an `Origin` equal to the public origin.

#### Scenario: SEC-002.1 — Secure cookie over HTTPS
- GIVEN LAN mode on the disposable staging stack
- WHEN `POST /api/v1/auth/login` succeeds with `Origin: <public origin>`
- THEN `Set-Cookie: p2_session=…; Secure; HttpOnly; SameSite=Strict; Path=/`

#### Scenario: SEC-002.2 — foreign origin rejected
- GIVEN an authenticated LAN session
- WHEN a non-GET request carries `Origin: https://evil.lan`
- THEN the request is rejected by the existing CSRF/origin check

### Requirement: REQ-SEC-003 Real client address for throttling
THE SYSTEM SHALL run LAN mode with no reverse proxy and with uvicorn proxy-header processing disabled, so `request.client.host` (used by the per-source login throttle) is the connecting device's LAN address and no `X-Forwarded-For`/`Forwarded` header can change it.

#### Scenario: SEC-003.1 — spoofed forwarded header ignored
- GIVEN LAN mode
- WHEN a login request carries `X-Forwarded-For: 10.9.9.9`
- THEN the throttle records the TCP peer address, not `10.9.9.9`

### Requirement: REQ-SEC-004 No API documentation surface
WHILE in LAN mode, THE SYSTEM SHALL not serve `/docs`, `/redoc` or `/openapi.json` (existing production behaviour), and `GET /openapi.json` SHALL NOT return the SPA.

#### Scenario: SEC-004.1 — docs hidden
- GIVEN LAN mode with SPA serving
- WHEN a client sends `GET /docs` or `GET /openapi.json`
- THEN neither returns API documentation or the OpenAPI document

### Requirement: REQ-SEC-005 Identity, tenant and RBAC unchanged
THE SYSTEM SHALL resolve identity only from the session cookie, the tenant only from `principal.organization_id`, and keep default-deny RBAC and MFA step-up unchanged in LAN mode.

#### Scenario: SEC-005.1 — regression
- GIVEN the change applied
- WHEN the tenant-isolation, RBAC, MFA and CSRF suites run
- THEN all pass with the same counts as the `a6f7d59` baseline, plus only the tests added by this change

### 4.3 NET — network exposure

### Requirement: REQ-NET-001 TLS listener on the configured LAN address
WHEN the LAN launcher starts, THE SYSTEM SHALL serve HTTPS (uvicorn `--ssl-certfile`/`--ssl-keyfile`) only on the configured bind address and port, and SHALL NOT open any plain-HTTP listener on a non-loopback address.

#### Scenario: NET-001.1 — plain HTTP refused
- GIVEN LAN mode running on `<lan-port>`
- WHEN a client sends plain HTTP to `<lan-port>`
- THEN no application response is served (TLS handshake failure / connection error)

### Requirement: REQ-NET-002 Databases stay on loopback
IF `P2_DATABASE_URL` or `P2_CONTROL_DATABASE_URL` in the private LAN config names a host that is not loopback (or a Unix socket), THEN THE SYSTEM's LAN launcher SHALL refuse to start; the runbook SHALL require PostgreSQL to listen only on loopback.

#### Scenario: NET-002.1 — LAN DB host refused
- GIVEN a private LAN config with `P2_DATABASE_URL=…@192.0.2.75:5432/p2`
- WHEN the launcher runs
- THEN it exits non-zero with a message that does not echo the URL's credentials

### Requirement: REQ-NET-003 Host exposure runbook
THE runbook SHALL document, as owner-executed steps, how to expose only `<lan-port>` from the WSL2 host to the LAN (mirrored networking or `netsh portproxy` [D6]), with an inbound firewall rule for `<lan-port>` whose remote addresses are only explicitly authorized device IPs (never a subnet or `Any`), how to toggle between host-only access (rule disabled) and single-device or listed-device access, and how to remove it.

#### Scenario: NET-003.1 — runbook review
- GIVEN the runbook
- WHEN the verifier reviews it
- THEN it contains apply, toggle (host-only ↔ authorized device IPs) and remove steps; every rule names explicit device IPs, never a subnet, range or `Any`; and no other port is exposed (no `5432`, `8000`, `5173`)

### 4.4 TLS — certificates

### Requirement: REQ-TLS-001 Local certificate tooling
WHEN the operator runs the certificate script, THE SYSTEM SHALL generate, using the existing `cryptography` dependency, a local CA (if absent) and a server certificate whose SAN lists exactly the configured `<lan-host>` values, write private keys with mode `0600` to a directory outside the repository, and never overwrite an existing CA without an explicit flag. [D2]

#### Scenario: TLS-001.1 — SAN and permissions
- GIVEN an empty output directory and `--host 192.0.2.75`
- WHEN the script runs
- THEN the server cert's SAN = `IP:192.0.2.75`, its validity is ≤ 825 days, and both key files have mode `0600`

#### Scenario: TLS-001.2 — refuses output inside the repository
- GIVEN an output directory inside the git worktree
- WHEN the script runs
- THEN it exits non-zero and writes nothing

### Requirement: REQ-TLS-002 Launcher certificate checks
IF the certificate or key is missing, the key is not `0600`/owned by the operator, the certificate is expired, or its SAN does not cover the host of every `ALLOWED_ORIGINS` entry, THEN THE SYSTEM's LAN launcher SHALL refuse to start.

#### Scenario: TLS-002.1 — SAN mismatch
- GIVEN a cert for `192.0.2.75` and `ALLOWED_ORIGINS=https://192.0.2.80:8443`
- WHEN the launcher runs
- THEN it exits non-zero

### 4.5 CFG — LAN launcher and private configuration

### Requirement: REQ-CFG-001 Fail-closed launcher
WHEN the LAN launcher is invoked with a private LAN config path, THE SYSTEM SHALL verify that the file is not a symlink, is owned by the current user and has no group/other permission bits, that it holds `P2_ENV=production`, a non-empty `P2_MFA_ENCRYPTION_KEY(S)`, https-only `ALLOWED_ORIGINS`, an existing dist directory and a free bind port; IF any check fails, THEN it SHALL exit non-zero without starting a process and without printing secret values.

#### Scenario: CFG-001.1 — world-readable config refused
- GIVEN a private LAN config with mode `0644`
- WHEN the launcher runs
- THEN it exits non-zero and starts nothing

#### Scenario: CFG-001.2 — occupied port refused
- GIVEN a process already listening on `<lan-port>`
- WHEN the launcher runs
- THEN it exits non-zero and the existing process is untouched

#### Scenario: CFG-001.3 — clean environment
- GIVEN the launcher's parent environment contains `P2_*`, `PG*` or `ALLOWED_ORIGINS` variables
- WHEN the launcher starts uvicorn
- THEN the child environment contains only the private config's values for those keys

### Requirement: REQ-CFG-002 No secrets in the repository
THE SYSTEM SHALL ship only a placeholder template of the private LAN config (no real key, password, certificate or IP of the owner's network), and `.gitignore` SHALL exclude `*.pem`/`*.key` under the LAN deploy folder.

#### Scenario: CFG-002.1 — secret scan
- GIVEN the final diff
- WHEN it is scanned for Fernet keys, PEM blocks and passwords
- THEN nothing is found apart from placeholders

### Requirement: REQ-CFG-003 Local dev mode untouched
THE SYSTEM SHALL leave `vite.config.ts`, `/home/gerar/p2-local/start_backend.py` and the local dev workflow unchanged.

#### Scenario: CFG-003.1 — unchanged files
- GIVEN the final diff
- WHEN it is listed
- THEN it contains no change to `frontend/vite.config.ts` and no file outside the repository

### 4.6 OPS — baseline, contract and rollout

### Requirement: REQ-OPS-001 No schema, contract or dependency change
THE SYSTEM SHALL introduce no migration, no DB object, no new backend/frontend dependency and no lockfile change; every frozen OpenAPI snapshot (`hashrelation/s01/t25`, `s02/t09`, `s03/t05`, `s06/t01`) SHALL remain byte-identical and the live export SHALL equal the `s06/t01` snapshot.

#### Scenario: OPS-001.1 — contract unchanged with SPA serving enabled
- GIVEN `P2_FRONTEND_DIST` set
- WHEN the contract suites run
- THEN all pass and the live OpenAPI export has no static-mount path

### Requirement: REQ-OPS-002 Validation before operational use
THE SYSTEM SHALL be validated in LAN mode against a disposable PostgreSQL cluster on non-operational ports before any start against the operational `p2`/`dms_control` databases, and promotion after Checkpoint C SHALL target both `P2-Implementations` and `main`, and activation on the operational host SHALL be a separate OWNER GATE executed only from promoted `main` after the owner's explicit final go-ahead.

#### Scenario: OPS-002.1 — staged smoke
- GIVEN the disposable cluster and staging certificates
- WHEN the launcher runs and a client loads `/`, logs in, completes MFA step-up and reads inventory
- THEN all steps succeed over HTTPS and nothing touches `:5432`, `p2` or `:8000`

### Requirement: REQ-OPS-003 Rollback
THE runbook SHALL define a rollback: stop the LAN process by its PID file, remove the host exposure and firewall rule, and restart the loopback launcher; rollback SHALL require no database change.

#### Scenario: OPS-003.1 — rollback drill
- GIVEN LAN mode running on staging
- WHEN the rollback steps are executed
- THEN `<lan-port>` no longer listens and the loopback launcher starts normally

### Requirement: REQ-OPS-004 Full regression
THE SYSTEM SHALL keep the full backend suite, `sql_tests`, mypy, frontend tests, lint and build green relative to the `a6f7d59` baseline.

#### Scenario: OPS-004.1 — regression gate
- GIVEN the change applied
- WHEN the full regression runs
- THEN there are 0 failures, and the counts equal the baseline plus the added tests

## 5. Traceability summary
21 requirements / 29 scenarios: APP 4/7, SEC 5/7, NET 3/3, TLS 2/3, CFG 3/5, OPS 4/4. Task mapping: `tasks.md` §2.
