---
name: spec-driven-change
description: Convert an approved change request into traceable OpenSpec specifications, EARS acceptance criteria, and scoped tasks for P2 without bypassing approval checkpoints.
---

# Purpose
Turn an authorized P2 change request into a reviewable specification. This skill describes a procedure; it does not grant authority to implement.

## Use when
A user requests a new feature, material behavior change, or clarification requiring OpenSpec artifacts. For a trivial, explicitly authorized correction, first determine whether existing governance permits a lighter path.

## Required context
- Read the repository's `AGENTS.md`, `docs/constitution.md`, and relevant OpenSpec conventions before editing.
- Inspect the current Season scope and the specific change directory; do not invent a Season, requirement ID, or file naming convention.
- Read relevant code, schemas, tests, and API contracts to identify the actual baseline.

## Procedure
1. Restate the requested outcome, affected users, boundaries, and non-goals. Distinguish user facts from assumptions.
2. Map the change to the approved Season, existing REQ-* identifiers, and applicable constitutional invariants.
3. Identify unresolved questions that affect correctness, security, database behavior, or API compatibility; request decisions instead of guessing.
4. Produce or update the OpenSpec artifacts required by the repository's **current** governance. Use EARS-style requirements where appropriate, with explicit positive, negative, and authorization scenarios.
5. Record dependencies, backward compatibility, tenant scope, database authority, acceptance tests, and migration implications.
6. Present a concise change summary and ask for approval at the checkpoint required by `AGENTS.md` before progressing.
7. Once the task is complete, follow `AGENTS.md` for updating `MEMORY.md`; keep it accurate and nonredundant.

## Guardrails
- Never create a parallel specification system, external issue, or remote publication without explicit authorization.
- Never treat a proposed specification as implementation approval.
- Do not rewrite the Constitution, Season order, or unrelated OpenSpec changes.
- Do not run migrations or mutate operational data.

## Output
Affected artifacts; traceability to REQ-*; unresolved decisions; acceptance criteria; test implications; explicit approval status.
