# EARS Requirements — saas-security-hardening: Admin Login TOTP, Destructive Step-Up, HTTP Hardening

**Change ID:** `saas-security-hardening` · **Derived from:** `spec.md` v1.1 (2026-12-16, lean-scope revision r2).
- Each sentence is copied word for word from the `### Requirement:` statement in `spec.md`, without decision tags. Bulleted lists in `spec.md` are joined into one sentence with semicolons.
- If this file differs from `spec.md`, `spec.md` prevails and this file is regenerated, never edited by hand.

**Totals:** 24 requirements and 49 scenarios: MFA 9/19, ENR 2/5, STEP 2/5, HTTP 4/10, ISO 2/4, REPO 1/1, OPS 4/5. Patterns: ubiquitous 11, event-driven 6, state-driven 2, unwanted behavior 5 (two complex).

## MFA — login TOTP for admin roles
| REQ | Pattern | EARS |
|---|---|---|
| REQ-MFA-001 | event-driven | WHEN a PA or OA account submits a valid password to `POST /api/v1/auth/login`, THE SYSTEM SHALL issue an MFA-pending session instead of an active session, returning the existing `AuthResponse` shape with `permissions: []` and a usable `csrf_token`. |
| REQ-MFA-002 | state-driven | WHILE a session is MFA-pending, THE SYSTEM SHALL answer every request that resolves a principal, except the pre-MFA routes, with `401` and code `MFA_LOGIN_REQUIRED`, before any permission check and without opening any tenant database connection. |
| REQ-MFA-003 | event-driven | WHEN an MFA-pending session submits a valid TOTP code to `POST /api/v1/auth/totp/verify`, THE SYSTEM SHALL, in one transaction: revoke the pending session; issue a fresh active session with a new token, a new CSRF binding and the standard elevation, set through a new `p2_session` cookie in the same response; record an `mfa` success event and a `session` event marked as rotated in the security audit. The new session's CSRF token SHALL be obtainable through `GET /api/v1/auth/me`, with no change to the `totp/verify` response schema. |
| REQ-MFA-004 | unwanted | IF an MFA-pending session's TOTP challenge closes, THEN THE SYSTEM SHALL revoke that session. The TOTP limits (glossary) SHALL keep their current values and behaviour: the challenge closes on the 5th wrong code for the same session; 3 closed challenges for the same login within 15 minutes block verification until 15 minutes after the last one; a TOTP step is never accepted twice. The password login throttle SHALL also stay unchanged. |
| REQ-MFA-005 | ubiquitous | THE SYSTEM SHALL treat an MFA-pending session as invalid once 300 seconds have passed since its creation, like any expired session. |
| REQ-MFA-006 | unwanted | IF a PA or OA account without a TOTP secret submits a valid password, THEN THE SYSTEM SHALL create no session, answer `403` with code `MFA_ENROLLMENT_REQUIRED`, and record the refusal in the security audit. |
| REQ-MFA-007 | event-driven | WHEN an SZ or TC account submits a valid password, THE SYSTEM SHALL issue an active session with its effective permissions, exactly as before this change. |
| REQ-MFA-008 | event-driven | WHEN control migration `0002` is applied, THE SYSTEM SHALL revoke every unrevoked session that belongs to a PA or OA account and SHALL leave SZ/TC sessions untouched. |
| REQ-MFA-009 | event-driven | WHEN the login response's role is PA or OA, THE SYSTEM's login view SHALL show a 6-digit TOTP step and enter the application only after `POST /auth/totp/verify` succeeds and `GET /auth/me` returns the principal. Cancelling SHALL log out. All new UI text SHALL be Spanish. |

## ENR — enrollment bootstrap
| REQ | Pattern | EARS |
|---|---|---|
| REQ-ENR-001 | unwanted (complex) | WHEN the host operator runs the provisioning CLI subcommand `enroll-admin-totp --login <login>` for an active PA or OA account without a TOTP secret, THE SYSTEM SHALL: require the login to be typed again as confirmation; generate a fresh secret and show it once; store it encrypted, together with the accepted step, only after a valid confirmation code; revoke the account's sessions; record an audit event. IF the account is not PA/OA, is inactive, already has a secret, or the code is invalid, THEN it SHALL refuse with no change. `recover-admin` stays the path to replace an existing secret. |
| REQ-ENR-002 | ubiquitous | THE SYSTEM SHALL provide `enroll-admin-totp --list`, which prints the login and role of every active PA/OA account without a TOTP secret, never prints a secret, and exits non-zero when the list is not empty. |

## STEP — step-up on destructive routes
| REQ | Pattern | EARS |
|---|---|---|
| REQ-STEP-001 | ubiquitous | THE SYSTEM SHALL include in `ROUTE_MFA`, in addition to its 6 existing routes, exactly these routes, and SHALL answer them with `403 MFA_REQUIRED` and no data change when the session has no valid elevation: `POST /api/v1/ajustes/stock-almacen`; `POST /api/v1/fibra/ajuste`; `PATCH /api/v1/fibra/materiales/{material_id}`; `DELETE /api/v1/fibra/materiales/{material_id}`; `POST /api/v1/inventario/mover`; `POST /api/v1/movimientos/{movimiento_id}/cancelar`; `DELETE /api/v1/equipos/{equipo_id}`. |
| REQ-STEP-002 | event-driven | WHEN a destructive operation started from the UI answers `403 MFA_REQUIRED`, THE SYSTEM's frontend SHALL open the existing TOTP elevation dialog and retry the operation once, only after a successful verification; cancelling SHALL leave the data unchanged and show no error toast. |

## HTTP — security headers and request size
| REQ | Pattern | EARS |
|---|---|---|
| REQ-HTTP-001 | ubiquitous | THE SYSTEM SHALL add these headers to every HTTP response it sends, including API, SPA static, error, `404`, `413` and unhandled-exception `500` responses, without replacing a value that a handler already set: `Strict-Transport-Security: max-age=31536000; includeSubDomains`; `X-Content-Type-Options: nosniff`; `X-Frame-Options: DENY`; `Referrer-Policy: no-referrer`; `Content-Security-Policy: default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; font-src 'self'; connect-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'self'`. |
| REQ-HTTP-002 | ubiquitous | THE SYSTEM SHALL implement the header and size-guard middlewares as pure ASGI callables (not `BaseHTTPMiddleware`), registered in `backend/app/main.py` as the outermost middlewares, passing non-HTTP scopes through untouched and keeping streamed responses streamed. |
| REQ-HTTP-003 | unwanted (complex) | THE SYSTEM SHALL run the production build (`pnpm build`) served in LAN mode under the CSP of REQ-HTTP-001 with no CSP violation. IF a violation is observed, THEN the policy SHALL be relaxed only by the minimum directive source needed, and that change SHALL be recorded in this requirement before the task closes. |
| REQ-HTTP-004 | unwanted | IF a request body exceeds 1 MiB, or 8 MiB on the bulk routes, as declared by `Content-Length` or as counted while it streams, THEN THE SYSTEM SHALL answer `413` with code `PAYLOAD_TOO_LARGE` in the standard error envelope (`{"error": {"code", "message", "coordinates"}}`) without the route handler running. |

## ISO — tenant and Unit isolation proof (SZ/TC)
| REQ | Pattern | EARS |
|---|---|---|
| REQ-ISO-001 | ubiquitous | THE SYSTEM SHALL serve SZ and TC sessions of organization A only from A's tenant database, so that no read or write by them returns, changes or connects to organization B's data, whatever identifiers the request contains. |
| REQ-ISO-002 | state-driven | WHILE an SZ or TC account is assigned only to Unit U1 of its organization, THE SYSTEM SHALL deny its requests on any other Unit U2 of the same organization and SHALL leave U2 out of its lists and reports. |

## REPO — repository hygiene
| REQ | Pattern | EARS |
|---|---|---|
| REQ-REPO-001 | ubiquitous | THE SYSTEM's repository SHALL contain a root `.gitignore` with the root-anchored rules `/.env`, `/*.key` and `/*-key.pem`, without ignoring any tracked file such as `backend/.env.example` or `frontend/.env.example`. |

## OPS — contract, migration and regression
| REQ | Pattern | EARS |
|---|---|---|
| REQ-OPS-001 | ubiquitous | THE SYSTEM SHALL keep every frozen OpenAPI snapshot (`hashrelation/s01/t25`, `s02/t09`, `s03/t05`, `s06/t01`) byte-identical, and the live export SHALL equal the `s06/t01` snapshot. |
| REQ-OPS-002 | ubiquitous | THE SYSTEM SHALL: add `sessions.mfa_pending`, and the control runtime role's SELECT and INSERT column grants on it, only through a new control revision `0002`, which applies and downgrades cleanly on a disposable cluster; set `EXPECTED_CONTROL_REVISION` to `0002` wherever it is declared; add no tenant migration. The operational upgrade of the control database SHALL be a separate OWNER GATE, executed only after a verified backup and an empty `enroll-admin-totp --list`, re-checked after the backend stops. |
| REQ-OPS-003 | ubiquitous | THE SYSTEM SHALL add no backend or frontend dependency and change no lockfile, `pyproject.toml` or `package.json`. |
| REQ-OPS-004 | ubiquitous | THE SYSTEM SHALL pass every applicable suite (backend `pytest`, `sql_tests`, mypy, frontend tests, lint and build) with no new failure. Any remaining failure SHALL be a documented pre-existing one, named explicitly in the evidence; today that is `test_s06_metricas::test_metricas_volumen`, an in-suite timing failure. |
