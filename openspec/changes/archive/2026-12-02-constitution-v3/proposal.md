# Proposal: Constitution v3 (six principles)

**Status:** approved by the owner 2026-12-02 (decision D-137, `docs/seasontasks.md` §F), applied and archived the same day.
**Changed file:** `docs/constitution.md` (v2.0, ratified 2026-11-03 as D-001 → v3).

## Why
Constitution v2.0 (13 sections plus an appendix) mixed permanent invariants with Season-level functional rules and operational procedure, which duplicated and contradicted the agent instructions. v3 keeps only permanent invariants; the rest already lives in `AGENTS.md`, the Season sources and each change's `spec.md`.

## What changes
- `docs/constitution.md` is replaced by six principles: simple stack; specification-driven development; separated authority and intact transactions; evidence before completion; protected data and access; English engineering with Spanish operators.
- The v2.0 text stays recoverable from Git history (last committed before `794733f`).

## Preserved invariants
Database-per-tenant with a central control database, server-side authentication, RBAC, MFA for privileged operations, tenant isolation, PostgreSQL authority over stock and valuations, no negative stock, atomic movements and append-only audit history. Principles 3 and 5 state the invariants; the approved S01 change (`openspec/changes/archive/2026-11-s01-identidad-tenant-rbac/`) and `AGENTS.md` define the database-per-tenant architecture (former v2 §3.4).

## Mapping of former v2 anchors (for reading historical references)
| v2.0 | v3 |
|---|---|
| §1 Specification supremacy, §9 API contract stability, §13 amendments | Principle 2; the amendment rule is the v3 header |
| §2 Domain invariants, §5 Atomicity and recoverability | Principle 3 |
| §3 Tenant isolation (incl. §3.4 database-per-tenant), §4 Security, §10 Auditability | Principle 5 (append-only audit also principle 3) |
| §12 Quality and definition of done | Principle 4 |
| §11 Language and UX boundaries | Principle 6 |
| §6–§8 Unit operations, stock health and notifications, reports | Not constitutional in v3; these are Season requirements (S02–S06 sources in `docs/Seasons.md`, then each change's `spec.md`) |

v2 references in dated ledger entries and archived changes remain historical evidence and are not rewritten.
