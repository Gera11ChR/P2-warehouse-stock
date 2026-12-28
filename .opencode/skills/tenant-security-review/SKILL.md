---
name: tenant-security-review
description: Review P2 identity, session, MFA, CSRF, RBAC, and tenant-boundary changes with server-side authorization checks.
---

# Purpose
Review security-sensitive changes to P2's central identity plane and per-tenant operational plane.

## Use when
Authentication, account management, roles, permissions, privileged operations, tenant routing, session cookies, or cross-tenant data access changes.

## Baseline
- Read `AGENTS.md`, `docs/constitution.md`, the approved security specification, and actual code/configuration.
- Verify requirements against current repository state; do not assume earlier implementation summaries are current.

## Review steps
1. Draw the trust boundary: browser, API, central control DB, tenant DB, and any privileged provisioning process.
2. Verify server-side authentication and authorization on each affected API; never rely on hidden frontend controls.
3. Check tenant identity derivation and DB routing; test access denial across organizations.
4. Review RBAC scope by organization and assigned unit; platform administrators do not automatically receive tenant operational access.
5. Check password handling, opaque revocable sessions, cookie flags, CSRF, inactivity/absolute expiry, and logout/revocation behavior against approved specs.
6. Review offline-capable TOTP elevation and rate limiting for privileged operations where applicable.
7. Check error messages, logging, audit events, and absence of credentials or session tokens in output.
8. Define positive, negative, expired-session, privilege-escalation, and cross-tenant test cases.

## P2 rules
- **Uploads:** validate every uploaded file by type, size and content.
- **Denied attempts:** verify that they are recorded in the security audit as the spec requires.

## Guardrails
- Never reveal or copy `.env`, secret keys, TOTP seeds, password hashes, session tokens, or real user data into reports.
- Never disable security controls to make a test pass.
- Never grant roles, change live credentials, or modify production configuration without explicit approval.
- Do not make external calls or publish security details without authorization.

## Output
Threat boundaries; authorization matrix; verified controls; missing tests; prioritized findings with evidence and remediation suggestions.
