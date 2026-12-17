# Proposal — red-deploy: LAN / Local-Network Deployment Configuration

**Change ID:** `2026-12-red-deploy` · **Branch:** `red-deploy` (from `P2-Implementations` `a6f7d59`) · **Status:** Checkpoint AB APPROVED 2026-12-15 (D1–D8 ratified; D6 refined to authorized device IPs only, D8 refined to promote to `P2-Implementations` + `main`) · **Type:** standalone change (not a season)
**Governance:** `docs/constitution.md` v3 (principles 1–6), `AGENTS.md`. Identity/tenant/MFA/RBAC baseline: archived S01 change (unchanged).
**Companions:** `spec.md` (canonical), `EARS.md` (derived), `plan.md`, `tasks.md`.

## 1. Motivation
Today DMS-TELECOM is reachable only from the host itself: the backend is on `127.0.0.1:8000` and Vite is on `127.0.0.1:5173`. Operators (Administrador, Supervisor, Técnico) need to use it from other devices on the same local network. This change defines a supported, secure and reversible **LAN mode**. It does not weaken any security invariant and it does not touch inventory data.

## 2. Current state (verified at `a6f7d59`)
- **Config guard:** `backend/app/config.py` `validate_settings` → `_secure_cookies_possible`. Any `ALLOWED_ORIGINS` entry that is not `https://` is refused unless it is loopback in `development`. **Plain HTTP on the LAN therefore cannot start**, by design (S01, REQ-AUTHN-004). `backend/.env.example` already says "HTTPS obligatorio fuera de loopback".
- **Cookies:** `p2_session` is `HttpOnly`, `SameSite=Strict` and `Path=/`. `Secure` is set when `ENV == "production"` or the scheme is `https` (`app/auth/router.py::_secure_cookie`).
- **CSRF:** every non-GET request needs `X-CSRF-Token` and an `Origin` that is in `ALLOWED_ORIGINS` (`app/auth/csrf.py`).
- **Throttling:** the per-source login throttle uses `request.client.host` (`app/auth/router.py:88`). With a proxy in front (Vite `changeOrigin` proxy, nginx…), **every LAN client looks like `127.0.0.1`**. One person's typos could then lock out every user (20 failures / 15 min).
- **Frontend:** `VITE_API_BASE_URL` defaults to the relative `/api/v1`. Navigation is state-based: no router and no deep links, so `index.html` at `/` is enough. `vite.config.ts` already reads `DEV_SERVER_HOST`/`DEV_ALLOWED_HOSTS`, but the Vite dev server is not a production server.
- **Docs surface:** `/docs`, `/redoc` and `/openapi.json` are served only when `P2_ENV=development`.
- **Runtime:** `/home/gerar/p2-local/start_backend.py` (outside the repo) starts `main` with loopback only and asserts dev/loopback origins. It must stay untouched.
- **Host:** Linux under **WSL2**. LAN devices cannot reach WSL2 ports unless the Windows host uses mirrored networking or a `netsh portproxy`, plus a Windows Firewall rule.
- **Available without new dependencies:** uvicorn ≥0.54 (native TLS), Starlette `StaticFiles`, and `cryptography` (enough to create a local CA and certificates).
- **Misleading sample:** `backend/.env.example` shows a "Red LAN" `P2_DATABASE_URL` pointing PostgreSQL at a LAN IP. This contradicts keeping the DB off the network.

## 3. Change
- **Backend (small, opt-in):** a new setting `P2_FRONTEND_DIST`. When it is set and valid, the app serves the built SPA at `/` through a guarded static mount that never answers `/api/*`. When it is unset, nothing changes.
- **Deploy tooling (new, outside `app/`):**
  - a fail-closed LAN launcher (uvicorn + TLS, no proxy headers, private 0600 config, loopback-only DB URLs, cert/SAN checks, PID file);
  - a local CA / server-certificate script built on `cryptography`;
  - a placeholder config template;
  - a LAN runbook covering WSL2 exposure, firewall, installing the CA on operator devices, start/stop and rollback.
- **Docs:** correct the LAN sections of `backend/.env.example` and `frontend/.env.example`, and add a README pointer.
- **No:** migration, DB object, API contract change, new dependency, lockfile change, auth/RBAC/tenant policy change, or change to `vite.config.ts` or `p2-local`.

## 4. Out of scope
- Internet or public exposure, public DNS, Let's Encrypt/ACME, VPN.
- Reverse proxies (nginx/Caddy/Traefik), containers, systemd/Windows services and auto-start at boot (possible follow-up).
- Relaxing the HTTPS-outside-loopback rule, or adding HTTP→HTTPS redirect listeners.
- Exposing PostgreSQL, `:8000` or the Vite dev server to the LAN.
- New security headers (CSP, HSTS, X-Frame-Options): recorded as a residual for a follow-up change.
- Multi-host or high-availability setups, load balancing.
- Any data, ledger, permission or catalog change.

## 5. Risks
- **Trust prompts on devices.** Operators' browsers must trust the local CA [D2]. If it is not installed, users see warnings and may learn to click through them. The runbook covers per-OS installation.
- **IP drift.** If the host's LAN IP changes (DHCP), the certificate SAN and `ALLOWED_ORIGINS` break. Mitigation: a DHCP reservation or a local DNS name [D3]. The launcher fails closed on a SAN mismatch.
- **WSL2 networking variance.** Mirrored mode needs a recent Windows 11 build, and `portproxy` breaks when the WSL2 IP changes after a restart. The runbook covers both [D6].
- **Exposure surface.** The app becomes reachable by any LAN device. Authentication, MFA, RBAC and throttling still apply. The firewall rule admits only explicitly authorized device IPs (D6); host-only mode is the rule disabled.
- **Contract drift from the mount.** A static mount must not appear in OpenAPI. The contract suites run with `P2_FRONTEND_DIST` set (REQ-OPS-001). Any diff is a STOP.
- **Operational activation.** Starting LAN mode against `p2`/`dms_control` is an owner-executed gate after promotion, requiring the owner's explicit final go-ahead. Rollback needs no DB change.

## 6. Owner decisions for Checkpoint AB
| # | Decision | Recommended default | Alternatives |
|---|---|---|---|
| D1 | Topology | **FastAPI serves the built SPA + uvicorn TLS, one origin, one process.** No proxy, so the real client IP reaches the throttle; no CORS needed; no new tool. | (b) Vite dev server on `0.0.0.0` with HTTPS: dev server, not hardened, proxy collapses client IP. (c) nginx/Caddy reverse proxy: new system tool, needs trusted-proxy handling. |
| D2 | TLS trust | **Local CA generated by our script (`cryptography`), installed once on each operator device.** | Self-signed server cert accepted per browser (warnings); an existing corporate CA. |
| D3 | Public host | **Fixed LAN IP with a DHCP reservation.** | Local DNS name (router/mDNS), which needs DNS support on the LAN. |
| D4 | Port | **`8443`.** | `443` (needs privileged bind/portproxy), other. |
| D5 | `P2_ENV` in LAN mode | **`production`** (persistent MFA key required, docs hidden, Secure cookies). | `development` is rejected anyway by the HTTPS rule for non-loopback. |
| D6 | WSL2 exposure | **Mirrored networking if the Windows build supports it; otherwise `netsh portproxy`.** Firewall rule: `<lan-port>` only, `-RemoteAddress` limited to explicitly authorized device IP(s), never the subnet; documented toggle host-only ↔ device IPs. *(Owner refinement at AB.)* | Run the backend natively on Windows (out of scope). |
| D7 | Verification tier | **One agent end to end, then an independent read-only diff review (verifier) and full regression before close.** | S03-strict (separate implementer/verifier + auditor). |
| D8 | Rollout | **After Checkpoint C, promote to both `P2-Implementations` and `main`. Operational activation is a separate OWNER GATE (T06), only on the owner's explicit final go-ahead.** *(Owner refinement at AB.)* | Activate in the same batch. |
