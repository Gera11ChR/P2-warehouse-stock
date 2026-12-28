# Memory history — December 2026

> **Historical, not authoritative.** Superseded or completed entries moved out of `MEMORY.md` on 2026-12-28. For current state read [`MEMORY.md`](../../MEMORY.md); for rules read [`AGENTS.md`](../../AGENTS.md) and [`docs/constitution.md`](../constitution.md).
> Account names and credentials are deliberately omitted. `/tmp/...` paths are recorded as they were and may no longer exist.

## 1. Superseded PostgreSQL listen-address warning

- **Old claim (observed 2026-12-15):** operational PostgreSQL listened on `0.0.0.0:5432` / `[::]:5432` and had to become loopback-only before mirrored WSL networking (T06 precondition of `2026-12-red-deploy`; owner-executed change).
- **Superseded:** recorded as loopback-only on 2026-12-18 and confirmed on 2026-12-28 (`listen_addresses = 'localhost'`; the only listener is `127.0.0.1:5432`).

## 2. Superseded LAN configuration snapshots

### 2026-12-18 — first `:8443` activation
- Branch `port-8443-local-https` from `main` `0e73648`; no code change.
- `ALLOWED_ORIGINS=https://192.168.18.61:8443,https://192.168.30.209:8443`; `P2_FRONTEND_DIST` moved from the `P2-Implementations` dist to `/home/gerar/P2/frontend/dist`.
- Leaf reissued from the existing CA with SAN `192.168.18.61, 192.168.30.209`, valid to 2029-03-22. Previous files in `~/p2-local/lan-backup-20261218T150800Z/`.

### 2026-12-21 — `launch_lan.sh` introduced
- Origins became loopback, `localhost` and the current `eth1` address. Leaf SAN `127.0.0.1, localhost, 192.168.30.209, 192.168.18.61`, valid to 2029-03-25.
- Superseded by the leaf issued on 2026-12-23 (see `MEMORY.md`). The CA never changed.

## 3. Completed task logs

### `2026-12-red-deploy` (archived 2026-12-16)
- Branch `red-deploy` from `a6f7d59`. LAN mode: uvicorn TLS `:8443` serving API and `frontend/dist` same-origin (`P2_FRONTEND_DIST`, `app/spa.py`), fail-closed `backend/scripts/start_lan.py` and `lan_cert.py`, runbook `deploy/lan/README.md`.
- Checkpoint AB and Checkpoint C approved 2026-12-15. D6: firewall allows explicit device IPs only, plus the host-only toggle. D8: promote to `P2-Implementations` and `main`. T01–T05 done with verifier PASS; T06 closed out 2026-12-16 without re-running the runbook.
- **Pitfalls:** HTTPS is mandatory off loopback (keep `_secure_cookies_possible`); any proxy (Vite, nginx, `netsh portproxy`) collapses `request.client.host` for the login throttle, so prefer mirrored WSL networking; uvicorn trusts `X-Forwarded-For` from 127.0.0.1 by default, so always pass `--no-proxy-headers`; a mount at `/` must not match `/api`; port probes need `SO_REUSEADDR`.

### `saas-security-hardening` (promoted 2026-12-16, merge `a7c34e5`)
- Branch from `19ed2b9`; feature commit `409e45b`; `P2-Test_Imp` merge `e9fe59f`; promotion evidence `58e78f6`; rollout evidence `6891fce`.
- **Scope:** mandatory login TOTP for platform and organization admins (pending session `sessions.mfa_pending`, at most 300 s, verify/logout only, rotation on verify, `403 MFA_ENROLLMENT_REQUIRED` when unenrolled; Supervisor/Técnico unchanged; no OpenAPI change). Step-up `ROUTE_MFA` +7, 13 in total. Pure-ASGI `app/http_security.py`: 5 headers with strict CSP, body limit 1 MiB (8 MiB on the 3 bulk routes). CLI `enroll-admin-totp`. Zod `jitless` in `src/zodConfig.ts` to respect the CSP.
- **T08 evidence:** backend 1785 passed, SQL 50, mypy 121 clean, frontend 1105 passed, lint/build 0; staged HTTPS smoke and Chromium CSP walk (10 + 6 pages, zero CSP events).
- **T09 integration gates:** 75 + 160 + 245 passed, mypy clean, frontend 70 passed, lint/build 0. Verifier PASS; 3 Low findings fixed.
- **T10 rollout (2026-12-16, owner-executed):**
  - Backups in `/home/gerar/p2-backups/saas-pre0002-20261217T051638Z/` (sha256 prefixes: p2 `4c5a06d1…`, dms_control `952a2312…`), both restored into disposable clusters with matching counts.
  - `dms_control` `0001` → `0002` applied as `postgres`. `sessions.mfa_pending` is boolean NOT NULL default false; `dms_control_rt` has SELECT/INSERT only. The migration revoked 16 live admin sessions.
  - Smoke 10/10 PASS: health and 5 headers; pending login; `/auth/me` 401 `MFA_LOGIN_REQUIRED`; TOTP verify rotates the session; active `/auth/me` 200; old pending cookie 401 `SESSION_INVALID`; destructive route without elevation 403 `MFA_REQUIRED`; re-verify then business 404 with no data change; logout 204.
  - The Técnico login check was skipped for lack of a current credential; automated T04/T07 and the staging smoke cover it.

### `mobile-responsive` (merged 2026-12-17, merge `0e73648`)
- Branch from `6891fce`; feature commit `1dbe15e`; frontend only; 10 requirements, 18 scenarios. Checkpoint AB approved 2026-12-17.
- **Decisions:** D1 single `md` breakpoint, `max-md:` only · D2 drawer below 768 px reuses the single `<aside>/<nav>` and `useDialogA11y` · D3 wrappers first, then JS-gated cards for 5 operator tables · D4 two-row mobile header · D5 16 px mobile inputs in `index.css` · D6 shared 44 px `tap` class · D7 `role="dialog"` drawer · D8 overflow measured on `main.scrollWidth` plus bounding boxes · D9 tablets unchanged · D10 Modal a11y deferred · Q3 TOTP autofill out of scope · Q5 Chromium only at 360/430/767/768/1280.
- **Tests per task:** T04 11 · T05 65 · T06 13 · T07 111 · T08 179 (16 files) · T09a–e InventoryTable 11, FibraOptica 24, EquipoInventoryTable 22, Transferencias 30 + 36 · T10 92 (11 files) · T11 550 (50 files) · T12 430 (38 files).
- **T13:** `frontend/scripts/check-mobile-overflow.mjs` 96/96; full `pnpm test` 108 files / 1,156 tests; lint/build 0. Screenshots `/tmp/mobile-audit/T13-follow-up-3-final/`.
- **T14:** round 1 FAIL (FRM-001.1: auxiliary controls under 44 px in 6 files; `/tmp/mobile-audit/T14-verifier.md`). After a bounded correction the browser script passed 108/108 (`T14-reverify-evidence.md`); round 2 PASS, 18/18 scenarios (`T14-verifier-r2.md`).
- **Implementation pitfalls:** root `overflow-hidden` with `main` `overflow-y-auto` makes the `documentElement` overflow metric a false PASS; jsdom has no `matchMedia` and loads no Tailwind CSS; Sidebar tests pin exactly 6 buttons and one unnamed nav; Tailwind 4 `translate-x` uses the `translate` property.
- **Residual risks:** no literal `6891fce` screenshot diff; `MaterialDetailDrawer` scroll-to-action not exercised separately; no WebKit/iOS coverage.

### `metrics-unit-stock-donut` (promoted 2026-12-21, merge `cdf0507`)
- Commits `f748ff1` and `bf410f5`; contract `hashrelation/mud/t03`; no tenant migration. Deploy-tested on `test/deploy-metrics-unit-stock-donut`, whose tree was identical to the feature branch. Owner manual PASS on laptop and phone over `:8443`.

## 4. Detail condensed from the standing sections

- **S01–S06 commits:** S05 `0fd9707` (merge `8a9706b`), S06 `79cc582` (merge `517ba87`); archived at `caa6315`.
- **S06 residuals:** Supervisor/Técnico assigned to an inactive Unit receives 200 (spec-compliant, untested); audit-history scan has no index (0.449 s at probe volume); minimum-length donut arcs can overlap when percentages round to 0.0%; COB-002.1 asserted from Unit A only; hand-built JSON keeps decimals exact while the frontend reads numbers.
- **S05 residuals:** `crear_categoria` docstring disagrees with its route gate; no reactivation of soft-deleted catalog values; an inactive category is assignable through the API; `ums` is not in the tenant-isolation fingerprint.
- **S02 residuals:** no expression index on `auditoria_eventos.detalles->>'movimiento_id'`; the bell renders for an organization user without read permission (403 per poll).
- **Frontend residual:** inventory rows are typed by Axios generics, without Zod validation.
- **Metrics instant:** the TEAMS confirmation instant is `min(auditoria_eventos.created_at)` of its `TEAMS_TRANSFERENCIA` events; S02 notifications use the same rule.
- **RBAC note:** adding a permission code to the Supervisor/Técnico initial sets needs no control-DB data change; effective permissions are initial ∪ (grants ∩ ceiling).
- **Isolated staging recipe:** disposable cluster `:55432`; backend `:8001` with `P2_TENANT_SECRETS_FILE`, `P2_MFA_ENCRYPTION_KEY` and `ALLOWED_ORIGINS` including `:5174`; Vite `:5174` with `DEV_API_PROXY_TARGET=http://127.0.0.1:8001`. Never the operational `:5432`/`:8000`.
- **Running control-DB migrations as `postgres`:** a readable code copy under `/tmp`, a peer-authenticated socket URL for `dms_control`, and temporary traverse permission on the home and uv-python paths avoided the unreadable `.env`. Undo the permission afterwards.
