# Plan — red-deploy: LAN / Local-Network Deployment Configuration

**Change ID:** `2026-12-red-deploy` · **Derived from:** `spec.md` v1.1 · **Status:** Checkpoint AB APPROVED 2026-12-15 (D1–D8 ratified; D6 refined to authorized device IPs only, D8 refined to promote to `P2-Implementations` + `main`).

## 1. Architecture (D1)
```
Operator device ──HTTPS :8443──▶ Windows host (mirrored net / portproxy, firewall: :8443 from authorized device IPs only)
                                   └─▶ WSL2: uvicorn --ssl-* --no-proxy-headers  (app.main:app, P2_ENV=production)
                                         ├─ /api/v1/*  → existing routers (unchanged)
                                         └─ /*         → guarded StaticFiles(P2_FRONTEND_DIST)
                                         └─▶ PostgreSQL 127.0.0.1:5432 (control + tenant DBs; never on LAN)
```
Same origin, so the browser sends `Origin: https://<lan-host>:8443`, which must be the only `ALLOWED_ORIGINS` value. CORS is not used for same-origin requests, and the CSRF origin check stays as it is.

## 2. Backend change (T01)
**`backend/app/config.py`**
- New field `frontend_dist: Path | None` (`validation_alias="P2_FRONTEND_DIST"`, default `None`), exported as the module constant `FRONTEND_DIST`.
- `validate_settings` gains one block: if the field is set, the path must resolve to an existing directory with a regular-file `index.html`. Otherwise it raises `ConfigError("P2_FRONTEND_DIST no contiene un build válido (index.html)")`, which echoes no path or secret (REQ-APP-003).
- The `_secure_cookies_possible` logic stays untouched (REQ-SEC-001).

**`backend/app/main.py`**
- After all routers and exception handlers, and only if `FRONTEND_DIST` is set, `spa_mount(FRONTEND_DIST)` is appended to `app.router.routes`. It is a `SpaMount` (a `Mount` at `/` wrapping `StaticFiles(html=True)`), defined in the new `backend/app/spa.py`. *(As implemented; the draft named it `SpaStatic`.)*
- `SpaMount.matches` returns `Match.NONE` for non-HTTP scopes and for `/api` and `/api/*`. Those requests therefore never reach the mount: the API router keeps its JSON 404 and its 405 for a wrong method (REQ-APP-001.3), and `index.html` is never served for an API path.
- Starlette `StaticFiles` already rejects traversal outside `directory` (REQ-APP-001.4), and the tests assert it.
- Mounts are not part of the OpenAPI schema. The contract suites run with the variable set to prove it (REQ-OPS-001).
- In production, `/docs`, `/redoc` and `/openapi.json` are disabled. With the SPA mount they would fall through to `StaticFiles`, which returns 404 because no such file exists in `dist/` (REQ-SEC-004). The test asserts both "not the docs" and "not the OpenAPI JSON".
- No SPA history fallback is needed: navigation is state-based.

**Tests (new `backend/tests/test_red_deploy_spa.py`, edit `tests/test_config_security.py`)**
- These use the existing app-factory/reload pattern of `test_config_security.py`/`test_cors.py` with a tmp dist fixture: an `index.html` plus `assets/x.js`.
- They cover APP-001.1–4, APP-002.1, APP-003.1, SEC-001.1–2 and SEC-004.1, and run the contract suites with the variable set (OPS-001.1).

## 3. Deploy tooling (T02)
New folder `deploy/lan/` at the repo root (documentation and operator tooling, not app code), plus testable scripts in `backend/scripts/`, which run with the worktree venv:

| File | Purpose |
|---|---|
| `backend/scripts/lan_cert.py` | `--out DIR --host H [--host H2] [--days 825] [--force-ca]`. Creates `ca.key/ca.pem` (10 y, if absent) and `server.key/server.pem` (SAN = hosts, EKU serverAuth, ≤825 d). Keys are written `0600` via `os.open(..., 0o600)`. Refuses an output directory inside the git worktree or a symlinked one (REQ-TLS-001). |
| `backend/scripts/start_lan.py` | `--config PATH [--backend DIR] [--python PATH] [--check]`. Checks, in order: config file safety (not a symlink, owner, `& 0o077 == 0`); `P2_ENV=production`; MFA key present; https-only origins; DB URLs loopback or socket only (parsed with `sqlalchemy.engine.make_url`); dist valid; cert/key exist, key `0600`, cert not expired, SAN covers every origin host; bind port free; every `P2_*`/`ALLOWED_ORIGINS` key in `<backend>/.env` set explicitly in the config (verifier F1); no libpq `service=` parameter (L1). It then builds a clean environment (drops inherited `P2_*`, `PG*`, `UVICORN_*`, `ALLOWED_ORIGINS`) and `Popen`s `python -B -m uvicorn app.main:app --host <bind> --port <port> --ssl-certfile … --ssl-keyfile … --no-proxy-headers --no-server-header --no-access-log`, with a log and a PID file (`0600`) next to the config. Errors print the check name only, never values (REQ-CFG-001, TLS-002, NET-001/002, SEC-003). |
| `deploy/lan/lan.example.json` | Placeholder template: `P2_ENV`, DB URLs on `127.0.0.1`, `ALLOWED_ORIGINS=https://<LAN_HOST>:8443`, `P2_MFA_ENCRYPTION_KEY=<REPLACE>`, `P2_TENANT_SECRETS_FILE`, `P2_FRONTEND_DIST`, `LAN_BIND_HOST`, `LAN_PORT`, `LAN_CERT`, `LAN_KEY`. Launcher-only keys (`LAN_*`) are not passed to the app (REQ-CFG-002). |
| `deploy/lan/README.md` | Runbook: prerequisites; build (`pnpm build`); certificates; private config; PostgreSQL `listen_addresses='localhost'` check; WSL2 exposure (mirrored `.wslconfig` **or** `netsh interface portproxy add v4tov4 …`); inbound rule for 8443 with `-RemoteAddress` = authorized device IP(s) only (Windows Firewall for portproxy; Hyper-V firewall rule for mirrored mode), plus toggle host-only ↔ device IPs; CA install on Windows/Android/iOS/macOS; start/stop; health check; rollback; certificate renewal (REQ-NET-003, OPS-003). |
| `deploy/lan/.gitignore` | `*.pem`, `*.key`, `*.json` except `lan.example.json`, `*.pid`, `*.log`. |

**Tests (new `backend/tests/test_red_deploy_launcher.py`)**
- They exercise the check functions directly, with no real uvicorn: tmp configs/certs generated by `lan_cert.py`, mode/symlink/owner cases, http origin, LAN DB host, SAN mismatch, expired cert (generated with a past validity), occupied port (bind a socket in the test), environment scrubbing (CFG-001.3) and no secret in the error output.
- One test starts the launcher's uvicorn on an ephemeral loopback port with a test cert and asserts: an HTTPS `GET /` returns `index.html`; plain HTTP fails (NET-001.1); `X-Forwarded-For` does not change `request.client.host`. For SEC-003.1, no test-only route is added to the app. Instead, a failed login with a spoofed `X-Forwarded-For` is sent, and the test asserts that the source recorded by the throttle in the disposable control DB is the TCP peer address. It uses the existing helpers in `tests/helpers/entorno_aislado.py`.

## 4. Docs (T03)
- `backend/.env.example`: replace the "Red LAN" DB sample with a note that PostgreSQL stays on loopback in LAN mode; add `P2_FRONTEND_DIST`; point to `deploy/lan/README.md`.
- `frontend/.env.example`: state that LAN mode uses `pnpm build` served by the backend, and that `DEV_SERVER_HOST=0.0.0.0` is for development only, never for operators.
- `README.md`: one "LAN deployment" pointer line in the run section.

## 5. Staged validation (T04, REQ-OPS-002/003/004)
- Use the isolated staging recipe from `MEMORY.md`: a disposable cluster on `:55432` and a backend in LAN mode on loopback `127.0.0.1:18443` with a staging CA/cert for `127.0.0.1`. Operational `:5432`/`:8000`/`p2` are never touched.
- Smoke from the host: `curl --cacert` for `/` and for login → me → an MFA step-up route → an inventory GET.
- Manual, justified (multi-host): a real LAN device is out of reach on loopback staging, so that test moves to T06 activation.
- Rollback drill: stop by PID; the port is no longer listening.
- Full regression: backend `pytest tests/`, `sql_tests`, mypy, `pnpm test`, `pnpm lint`, `pnpm build`; secret scan of the diff; `git diff --stat` limited to the intended files.

## 6. Integration, promotion and activation
- **T05:** the Coordinator merges `red-deploy` into `P2-Test_Imp` and repeats the full regression there (Checkpoint C). After owner approval, promote to both `P2-Implementations` and `main`.
- **T06 (OWNER GATE, only on the owner's explicit final go-ahead; owner-executed with Coordinator support):** on the operational host, from `main`: build, certificates for the real LAN host, private config in `/home/gerar/p2-local/` (new file; the existing launcher is untouched), WSL2 exposure + firewall, CA on devices, start, and a smoke test from one LAN device. The rollback is documented and rehearsed in T04.

## 7. Requirement → task map
| Task | Requirements |
|---|---|
| T01 | APP-001..003, SEC-001, SEC-004, OPS-001 |
| T02 | TLS-001..002, CFG-001..002, NET-001..002, SEC-003 |
| T03 | NET-003, OPS-003, CFG-002, CFG-003 |
| T04 | APP-004, SEC-002, SEC-005, OPS-002, OPS-003, OPS-004, CFG-002 (secret scan), CFG-003 (diff check) |
| T05 | OPS-004 (integration worktree) |
| T06 | NET-003 (applied), OPS-002 (operational gate) |

## 8. Rejected alternatives
- **Allowing plain HTTP on the LAN:** weakens REQ-AUTHN-004 (cookies without `Secure`, credentials in clear on the LAN). This is an auth-policy change and is not proposed.
- **Vite dev server for operators:** not hardened, HMR surface, and the proxy hides client IPs.
- **nginx/Caddy:** an extra component and trusted-proxy configuration; it only adds value for multi-app or Internet hosting, which is out of scope.
- **Exposing PostgreSQL to the LAN** (the old `.env.example` sample): no requirement needs it, and it widens the attack surface on inventory data.
