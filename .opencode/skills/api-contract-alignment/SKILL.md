---
name: api-contract-alignment
description: Verify consistency across PostgreSQL models, FastAPI/Pydantic endpoints, OpenAPI, and React/TypeScript consumers in P2.
---

# Purpose
Detect and prevent contract drift between database, backend API, and frontend consumers.

## Use when
Changing endpoint routes, payloads, status codes, Pydantic models, ORM mappings, permissions, generated types, or frontend API calls.

## Procedure
1. Read `AGENTS.md`, relevant OpenSpec requirements, and the current contract baseline.
2. Identify affected data entities, DB constraints, Pydantic request/response models, endpoint semantics, OpenAPI operations, and frontend callers.
3. Compare field names, types, nullability, units, identifiers, enums, pagination, and error payloads.
4. Verify role and tenant authorization expectations on each operation, including negative scenarios.
5. Check backwards compatibility, migration ordering, and whether a contract is intentionally frozen.
6. Update or propose contract tests and frontend type checks for the actual affected paths.
7. Report mismatches and request approval before introducing breaking API changes.
8. Complete task memory updates per `AGENTS.md`.

## Guardrails
- Never infer a database rule solely from frontend behavior.
- Never silently change an approved or frozen contract.
- Do not edit unrelated modules or bypass OpenSpec change control.
- Never expose secrets or real tenant records in fixtures or reports.

## Output
Affected operations and consumers; field-level compatibility findings; authorization findings; required migrations/tests; explicit breaking-change assessment.
