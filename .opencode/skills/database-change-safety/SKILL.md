---
name: database-change-safety
description: Review PostgreSQL and Alembic changes against P2 inventory invariants, tenant isolation, migration safety, and the correct database target.
---

# Purpose
Evaluate database changes without compromising stock integrity, audit history, tenant isolation, or existing data.

## Use when
Reviewing or implementing SQL, PL/pgSQL, SQLAlchemy mappings, Alembic migrations, provisioning, connection routing, or database-related tests.

## Preconditions
- Read `AGENTS.md`, `docs/constitution.md`, relevant OpenSpec requirements, and the current schema/migration chain.
- Identify the exact database target: central control DB, a specific tenant DB, or disposable test DB.
- Determine whether the requested operation is read-only, a schema change, or a data mutation.

## Review steps
1. Confirm ownership of each table and operation (central identity/control vs tenant operational data).
2. Check that stock never becomes negative and that inventory changes are atomic and ledger-backed.
3. Preserve immutable audit and movement history; avoid silent corrections or destructive rewrites.
4. Review concurrent transactions, locking, idempotency, retries, rollback, and partial-failure behavior.
5. Check tenant selection, connection pools, query routing, and authorization boundaries; prohibit cross-tenant access.
6. For migrations, inspect upgrade/downgrade assumptions, preconditions, existing data, compatibility windows, and backup/restore requirements.
7. Define disposable-database tests, including failure injection, concurrency, authorization, and invariants.
8. Report findings and request approval for privileged/destructive operations before execution.

## P2 rules
- **Locking:** every balance mutation runs in one atomic transaction (inside a `fn_*` or equivalent), locks its rows with `FOR UPDATE`, and takes locks in a fixed, deterministic order. No read-then-write in Python.
- **Migrations:** every revision includes a sound `downgrade()`, and the tenant revision chain stays consistent with `EXPECTED_TENANT_REVISION` in `backend/app/revision.py`. Never edit an applied revision.
- **Tenant reach:** an operational schema change must reach every tenant database. Control-DB changes stay in `backend/alembic_control/`.
- **Catalog:** deactivate catalog items (soft-delete flag); never delete them physically.

## Guardrails
- Never execute schema/data changes against an operational or shared DB without explicit authorization and verified target.
- A Git worktree is not a database sandbox. Use an independently isolated test DB for risky verification.
- Do not assume a rollback is safe for destructive data migrations.
- Do not move PostgreSQL transaction authority into frontend logic or unverified Python calculations.
- Honor each worker's effective tool permissions; this skill grants none.

## Output
Target DB and risk classification; invariant checklist; migration and rollback notes; test evidence; unresolved risks; approval requirement.
