# MEMORY.md — P2 / DMS-TELECOM

## Current State
- Implemented (verified in code): FastAPI + Pydantic v2 + SQLAlchemy 2 + Alembic + PostgreSQL/PL-pgSQL backend; React 19 + TypeScript + Vite frontend; one central control DB (schema `0001`) plus one operational DB per tenant (revisions `0001–0031`).
- API domain modules: General/FO/Unidad inventory, transfers and returns, consumption (`seguimientos`) and Actividades, XLSX reports, auditing, users/permissions, platform administration.
- S01 (identity, tenant isolation, authentication, RBAC, MFA): `COMPLETED_APPROVED` by the owner on 2026-11-17 (D-136) and merged into `main` (`a8b60eb`). Its OpenSpec change is not archived; archiving was never authorized. S02–S06 are `NOT_STARTED`; no functional task is authorized.
- Last recorded S01 evidence (historical, NOT re-run since): 1,479 backend + 50 SQL tests, mypy clean, 962 frontend tests, frozen API contract of 74 operations (`docs/seasontasks.md` D-132).
- Owner-accepted S01 limitations: no standalone RBAC parity report (REQ-RBAC-010); strict `openspec validate` never passed (CLI not installed, equivalent check approved); TOTP elevation and admin writes not exercised in a real browser.
- Worktrees (verified, all clean): `P2` → `main`, `P2-Implementations` → `P2-Implementations`, `P2-Test_Imp` → `P2-Test_Imp`. `main` and `P2-Test_Imp` are at `a8b60eb`; `P2-Implementations` carries the governance commits (AGENTS.md, CLAUDE.md, MEMORY.md, egg-info untracked), not yet promoted. Only `P2` has a Python venv.
- Governance refactor in progress: AGENTS.md, CLAUDE.md and MEMORY.md done. Pending: Constitution v3, `openspec/config.yaml`, subagent de-duplication, archiving old governance files. Constitution v2.0, `.agents.md` and `openspec/openspec.yaml` still exist unchanged.

## Decisions and Rationale
- Backend-First (DB → API → contract check → frontend): stock rules live in the database, so the UI must not lead.
- PostgreSQL is the transactional authority for stock and persisted valuations (`fn_*`, CHECK constraints, append-only ledger triggers): correctness must hold whatever the client does.
- Central control DB + independent DB per tenant, tenant derived only from the server session: limits cross-tenant exposure and replaced the unauthenticated `X-Actor` header.
- Authorization and MFA are enforced on the server: hiding UI controls is not security.
- Spec-Anchored SDD with OpenSpec (spec → plan → tasks per change, specs evolve with approved code): keeps requirements traceable without a parallel framework.
- Three worktrees (stable / development / integration): validated work reaches `main` only with owner approval.
- One git-ignored venv per worktree (`uv sync --locked --extra dev`): an editable install is bound to the source tree that created it.
- English for engineering docs and agent instructions, Spanish for the operator UI and domain terms: operators speak Spanish; identifiers and contracts are not translated. UI labels (`Unidad`, `Transferencia`) differ from technical values (`TEAMS`, `DEVOL`), which were never renamed.
- Simple stack and concise governance, specialist subagents kept (only duplication removed): the old documents contradicted each other through over-engineering.

## Lessons Learned and Pitfalls
- `README.md` predates S01: verify commands and architecture against code and scripts, not the README.
- Worktrees isolate files, not PostgreSQL: the operational DB is shared. Never run destructive tests or migrations on it; tests use a private disposable cluster.
- Main's venv maps `app` to main's source. Never run another worktree's venv; build one per worktree.
- The frozen OpenAPI snapshot covers HTTP shape only, not DB invariants, migrations or runtime authorization.
- `*.egg-info` was tracked in Git and dirtied trees on install; it is now ignored.
- Duplication breeds contradiction: `.agents.md` repeated all 11 subagent prompts (~1,800 of 1,938 lines) and called `TEAMS`/`DEVOL` deprecated while the backend still uses them. Reference, do not copy.
- Old artifacts rot: `openspec/openspec.yaml` still describes `X-Actor` (pre-S01) and `t25.artifacts.sha256` lists pre-relocation paths. Check an artifact's date before trusting it.
- Code written is not work done: S01 tasks were blocked or corrected before approval (e.g. T31, T32). Claim completion only with fresh evidence and owner acceptance.
- Known open drift: Constitution v2 §6.2 (direct consumption) differs from the current `seguimientos` flow; it is assigned to S03. Record drift openly.

## Next Steps
- Governance, one step at a time, each needing owner approval: (1) Constitution v3 (six principles, ≤15 lines), then swap with v2; (2) fill `openspec/config.yaml`; (3) remove duplicated boilerplate from `.opencode/agents/` without reducing specialists; (4) archive `.agents.md` and `openspec/openspec.yaml` once migration is verified.
- Promote the governance commits to `P2-Test_Imp` and `main`, and create venvs in `P2-Implementations` and `P2-Test_Imp`: not done, owner approval required.
- Deferred by the owner: review of `docs/Seasons.md` and `docs/seasontasks.md` (possible conversion to OpenSpec), historical specs `openspec/specs/001–003`, archiving the S01 change.
- Functional development (S02 onward): Pending owner direction.
