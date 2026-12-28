---
name: regression-verification
description: Choose proportional verification for P2 changes using pytest, SQL tests, mypy, frontend tests, builds, and API contracts, reporting only actually executed evidence.
---

# Purpose
Verify a scoped change with reliable evidence and a minimal but sufficient test matrix.

## Use when
A code change is ready for validation, a regression is suspected, or an approval checkpoint requires test evidence.

## Procedure
1. Read `AGENTS.md`, applicable OpenSpec acceptance criteria, and the actual diff; classify affected layers and invariants.
2. Select the smallest meaningful test set first: focused pytest/SQL tests, type checks, frontend unit tests, contract tests, lint, or build as applicable.
3. Identify test prerequisites and database targets. Use disposable, isolated PostgreSQL databases; never rely on worktree separation for DB isolation.
4. Execute only commands permitted to the assigned agent and explicitly authorized for the environment.
5. When failures occur, distinguish newly introduced failures, pre-existing failures, environment failures, and unverified hypotheses.
6. Expand to integration or broader suites when the change surface warrants it.
7. Compare actual behavior with EARS acceptance criteria, negative cases, authorization requirements, and constitutional invariants.
8. Report exact commands, execution location, timestamps if available, counts, failures, and skipped checks.
9. At task completion, update `MEMORY.md` as required by `AGENTS.md`, preserving a clear distinction between current and historical test results.

## P2 rules
- **Transactional operations** (transfers, returns, closures, adjustments, cancellations): assert both the HTTP response (status and error envelope) and the persisted database state.
- **Cancellations:** assert an exact reversal, and that repeating the cancellation is rejected.
- **Concurrency:** assert invariants (no negative balance, no partial movement, final state matches the operations that succeeded). Assert a specific number of successes only when the scenario makes it deterministic.
- **Traceability:** cite the spec's `REQ-<DOMAIN>-<NNN>` id in the test name or docstring. A requirement with a missing or vacuous test is a FAIL.

## Guardrails
- Never point a test at `p2` or `p2_test`; use only the private disposable cluster.
- Never claim a PASS for a command that was not executed.
- Never change tests solely to conceal a genuine product defect.
- Never run destructive migrations or tests against operational databases.
- Do not expand task scope or implement unrelated fixes without approval.

## Output
Changed surface; test selection rationale; exact executed commands; PASS/FAIL/SKIP results; evidence; residual risks; checkpoint recommendation.
