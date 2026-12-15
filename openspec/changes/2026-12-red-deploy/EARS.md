# EARS Requirements — red-deploy: LAN / Local-Network Deployment Configuration

**Change ID:** `2026-12-red-deploy` · **Derived from:** `spec.md` v1.1 (2026-12-15).
- Each sentence is copied word for word from the `### Requirement:` statement in `spec.md`, without decision tags.
- If this file differs from `spec.md`, `spec.md` prevails and this file is regenerated, never edited by hand.

**Totals:** 21 requirements and 29 scenarios: APP 4/7, SEC 5/7, NET 3/3, TLS 2/3, CFG 3/5, OPS 4/4. Patterns: ubiquitous 11, event-driven 5, unwanted behavior 4 (one complex), state-driven 1.

## APP — same-origin frontend serving
| REQ | Pattern | EARS |
|---|---|---|
| REQ-APP-001 | event-driven | WHEN `P2_FRONTEND_DIST` is set to a directory containing `index.html`, THE SYSTEM SHALL serve that directory's files at `/` (with `GET /` returning `index.html`), and every `/api/...` path SHALL be resolved only by the API routers. |
| REQ-APP-002 | event-driven | WHEN `P2_FRONTEND_DIST` is unset, THE SYSTEM SHALL mount no static route and behave exactly as at `a6f7d59`. |
| REQ-APP-003 | unwanted | IF `P2_FRONTEND_DIST` is set but is not an existing directory containing a regular-file `index.html`, THEN THE SYSTEM SHALL refuse to start with a `ConfigError` whose message contains no secret. |
| REQ-APP-004 | ubiquitous | THE SYSTEM SHALL build the frontend for LAN mode with the existing relative `VITE_API_BASE_URL=/api/v1` default, without frontend source changes. |

## SEC — security invariants in LAN mode
| REQ | Pattern | EARS |
|---|---|---|
| REQ-SEC-001 | ubiquitous | THE SYSTEM SHALL keep `_secure_cookies_possible` / `validate_settings` unchanged, so LAN mode starts only with `P2_ENV=production` and `ALLOWED_ORIGINS` containing only `https://` public origins. |
| REQ-SEC-002 | event-driven | WHEN a login succeeds in LAN mode, THE SYSTEM SHALL issue `p2_session` with `Secure`, `HttpOnly`, `SameSite=Strict` and `Path=/`, and non-GET requests SHALL still require `X-CSRF-Token` plus an `Origin` equal to the public origin. |
| REQ-SEC-003 | ubiquitous | THE SYSTEM SHALL run LAN mode with no reverse proxy and with uvicorn proxy-header processing disabled, so `request.client.host` (used by the per-source login throttle) is the connecting device's LAN address and no `X-Forwarded-For`/`Forwarded` header can change it. |
| REQ-SEC-004 | state-driven | WHILE in LAN mode, THE SYSTEM SHALL not serve `/docs`, `/redoc` or `/openapi.json` (existing production behaviour), and `GET /openapi.json` SHALL NOT return the SPA. |
| REQ-SEC-005 | ubiquitous | THE SYSTEM SHALL resolve identity only from the session cookie, the tenant only from `principal.organization_id`, and keep default-deny RBAC and MFA step-up unchanged in LAN mode. |

## NET — network exposure
| REQ | Pattern | EARS |
|---|---|---|
| REQ-NET-001 | event-driven | WHEN the LAN launcher starts, THE SYSTEM SHALL serve HTTPS (uvicorn `--ssl-certfile`/`--ssl-keyfile`) only on the configured bind address and port, and SHALL NOT open any plain-HTTP listener on a non-loopback address. |
| REQ-NET-002 | unwanted | IF `P2_DATABASE_URL` or `P2_CONTROL_DATABASE_URL` in the private LAN config names a host that is not loopback (or a Unix socket), THEN THE SYSTEM's LAN launcher SHALL refuse to start; the runbook SHALL require PostgreSQL to listen only on loopback. |
| REQ-NET-003 | ubiquitous | THE runbook SHALL document, as owner-executed steps, how to expose only `<lan-port>` from the WSL2 host to the LAN (mirrored networking or `netsh portproxy`), with an inbound firewall rule for `<lan-port>` whose remote addresses are only explicitly authorized device IPs (never a subnet or `Any`), how to toggle between host-only access (rule disabled) and single-device or listed-device access, and how to remove it. |

## TLS — certificates
| REQ | Pattern | EARS |
|---|---|---|
| REQ-TLS-001 | event-driven | WHEN the operator runs the certificate script, THE SYSTEM SHALL generate, using the existing `cryptography` dependency, a local CA (if absent) and a server certificate whose SAN lists exactly the configured `<lan-host>` values, write private keys with mode `0600` to a directory outside the repository, and never overwrite an existing CA without an explicit flag. |
| REQ-TLS-002 | unwanted | IF the certificate or key is missing, the key is not `0600`/owned by the operator, the certificate is expired, or its SAN does not cover the host of every `ALLOWED_ORIGINS` entry, THEN THE SYSTEM's LAN launcher SHALL refuse to start. |

## CFG — LAN launcher and private configuration
| REQ | Pattern | EARS |
|---|---|---|
| REQ-CFG-001 | unwanted (complex) | WHEN the LAN launcher is invoked with a private LAN config path, THE SYSTEM SHALL verify that the file is not a symlink, is owned by the current user and has no group/other permission bits, that it holds `P2_ENV=production`, a non-empty `P2_MFA_ENCRYPTION_KEY(S)`, https-only `ALLOWED_ORIGINS`, an existing dist directory and a free bind port; IF any check fails, THEN it SHALL exit non-zero without starting a process and without printing secret values. |
| REQ-CFG-002 | ubiquitous | THE SYSTEM SHALL ship only a placeholder template of the private LAN config (no real key, password, certificate or IP of the owner's network), and `.gitignore` SHALL exclude `*.pem`/`*.key` under the LAN deploy folder. |
| REQ-CFG-003 | ubiquitous | THE SYSTEM SHALL leave `vite.config.ts`, `/home/gerar/p2-local/start_backend.py` and the local dev workflow unchanged. |

## OPS — baseline, contract and rollout
| REQ | Pattern | EARS |
|---|---|---|
| REQ-OPS-001 | ubiquitous | THE SYSTEM SHALL introduce no migration, no DB object, no new backend/frontend dependency and no lockfile change; every frozen OpenAPI snapshot (`hashrelation/s01/t25`, `s02/t09`, `s03/t05`, `s06/t01`) SHALL remain byte-identical and the live export SHALL equal the `s06/t01` snapshot. |
| REQ-OPS-002 | ubiquitous | THE SYSTEM SHALL be validated in LAN mode against a disposable PostgreSQL cluster on non-operational ports before any start against the operational `p2`/`dms_control` databases, and promotion after Checkpoint C SHALL target both `P2-Implementations` and `main`, and activation on the operational host SHALL be a separate OWNER GATE executed only from promoted `main` after the owner's explicit final go-ahead. |
| REQ-OPS-003 | ubiquitous | THE runbook SHALL define a rollback: stop the LAN process by its PID file, remove the host exposure and firewall rule, and restart the loopback launcher; rollback SHALL require no database change. |
| REQ-OPS-004 | ubiquitous | THE SYSTEM SHALL keep the full backend suite, `sql_tests`, mypy, frontend tests, lint and build green relative to the `a6f7d59` baseline. |
