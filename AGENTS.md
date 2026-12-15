# AGENTS.md — DMS-TELECOM (P2)

## Project Overview
DMS-TELECOM (P2) is a multi-tenant telecom inventory and material-traceability system: fiber-optic and other materials move from General/FO inventory to field Units under an auditable ledger. Spanish-speaking operators (Administrador, Supervisor, Técnico) run transfers, returns, consumption closures, Actividades and XLSX reports.

## Stack and Structure
- Backend `backend/`: Python ≥3.12, FastAPI, Pydantic v2, SQLAlchemy 2 (async, psycopg 3), Alembic, PostgreSQL/PL-pgSQL. Frontend `frontend/`: React 19, TypeScript, Vite 8, Tailwind 4, TanStack Query, Zod, Vitest, pnpm.
- Two database layers: one central control DB (identities, sessions, organizations, permissions, security audit; `alembic_control/`) and one independent operational DB per tenant (`alembic/`, revisions 0001–0033; stock logic in PL/pgSQL `fn_*`).
- `backend/app/`: `auth/` sessions, MFA, RBAC · `control/` control DB · `tenancy/` per-tenant engine resolution · `provisioning/` tenant lifecycle · `services/` + `api/v1/` business logic and routes. `backend/tests/` pytest; `backend/sql_tests/` SQL suites; `backend/legacy/` historical tooling (do not extend).
- Authority: `docs/constitution.md` permanent invariants · `openspec/changes/<active>/` current change · `hashrelation/` frozen S01 contract evidence · `.opencode/agents/` specialist subagents · `MEMORY.md` current state. `README.md` is the onboarding and navigation guide, not an authority. Historical, not authoritative: `openspec/changes/archive/` (except the archived S01 change `2026-11-s01-identidad-tenant-rbac/`, which remains the approved identity, tenant, authentication, MFA and RBAC requirements baseline), `openspec/specs/`, `docs/archive/`, `openspec/openspec.yaml` (pre-S01). `docs/constitution.md` is the sole active governance document in `docs/`; the S01–S06 season/context documents (`Seasons.md`, `seasontasks.md`, `Structure.txt`, `Design Observation 2.txt`, `DMS_TELECOM_DEMO_VISUAL_OPCION_C.html`) are archived under `docs/archive/s01-s06/` (historical, not authoritative).

## Commands
- Python env per worktree: `<worktree>/backend/.venv` (git-ignored; main, `P2-Implementations`, `P2-Test_Imp` each own one). Never run or reuse another worktree's venv or editable install. Create/sync with `cd backend && uv sync --locked --extra dev`; repeat after merges that change `pyproject.toml` or `uv.lock`. Never commit `.venv/` or `*.egg-info/`.
- Backend tests (private disposable PostgreSQL cluster, no shared DB touched): `cd backend && .venv/bin/python -m pytest tests/`; contract only: `... -m pytest tests/test_openapi_contract.py`.
- Local runtime (loopback :8000): `/home/gerar/P2/backend/.venv/bin/python -B /home/gerar/p2-local/start_backend.py`. It always serves `/home/gerar/P2` (main) against the operational DB `p2`; it does not run this worktree's code.
- Frontend: `cd frontend && pnpm install && pnpm dev` (Vite :5173, proxies `/api` to 127.0.0.1:8000); `pnpm test` · `pnpm lint` · `pnpm build` (`tsc -b && vite build`).
- State: `git status --short && git diff --stat`.

## Conventions
- Follow the surrounding file; existing backend docstrings/comments are largely Spanish. New agent and governance documents are English.
- Pydantic schemas live in `backend/app/schemas/` (`extra="forbid"`); business failures raise `BusinessRuleError`/`AuthorizationError` (`app/errors.py`) and return `{"error": {"code", "message", "coordinates"}}`.
- Migrations: `NNNN_snake_case.py`; stock/valuation logic goes in PL/pgSQL `fn_*`, not services.
- Frontend: `src/services/` API calls, `src/schemas/` Zod, `src/hooks/` TanStack Query hooks; tests in sibling `__tests__/`.
- UI labels: `Unidad`, `Inventario FO`, `Confirmar Transferencia`, `Confirmar Devolución`. Technical values `TEAMS`/`DEVOL` (movement types), API paths and DB names stay as-is. Do not translate domain identifiers or UI text.

## Domain Rules and Known Pitfalls
- Balances (General, FO, each Unidad) never go negative. PostgreSQL is the sole authority for stock transactions and persisted valuations; Python/React may only compute display values (formatting, visual totals).
- Transfers, returns and consumption closure are single atomic, idempotent transactions (`operaciones_idempotencia`).
- `auditoria_eventos` and `actas_reportes` are append-only (migration 0022); correct with counter-transactions. Never edit applied Alembic revisions; historical rows keep legacy values.
- Identity comes only from the server session cookie (+ `X-CSRF-Token`); no header/query/body selects user or organization. Privileged operations require MFA step-up. Authorization is default-deny and enforced server-side.
- Tenant is resolved only from `principal.organization_id`, fail-closed, never from client input or a default DB (`app/tenancy/resolver.py`).
- `hashrelation/s01/t25/openapi.snapshot.json` is the frozen HTTP contract (`tests/test_openapi_contract.py`). It does not replace DB invariants, migrations or runtime authorization.
- Venv isolation is not database isolation: worktrees share PostgreSQL. Tests use the private disposable cluster; never run destructive tests or migrations against the operational `p2` DB without explicit authorization.

## Working Method
- Worktrees: `/home/gerar/P2` (`main`, stable app) · `/home/gerar/P2-Implementations` (`P2-Implementations`, new development) · `/home/gerar/P2-Test_Imp` (`P2-Test_Imp`, integration/regression).
- Investigate → plan nontrivial work → OpenSpec spec/plan/tasks when functional requirements change → clarify and get approval for consequential decisions → implement small changes here → test → integrate and validate in `P2-Test_Imp` → promote to `main` only with owner approval.
- Database-backed features go Backend-First: DB → backend/API → contract check → frontend. Trivial fixes skip the full spec cycle.
- Orchestration: the primary agent is the Coordinator and the only one that spawns subagents; subagents never delegate. Flow: Coordinator → `planner` → owner approval when required → `implementer` (returns a dispatch; the Coordinator runs the specialists) → `verifier` (independent, read-only; PASS/FAIL/BLOCKED) → Coordinator → owner approval at a batch stop or season close. On FAIL: Verifier → Coordinator → authorized correction → re-verification. A PASS is not owner approval. Trivial fixes may skip `planner`/`implementer`; not every agent or skill is needed each time.
- Checkpoint AB *(owner-ratified 2026-12-07)*: one owner approval covers proposal, spec, ears, plan and tasks, with every scenario/AC traced, and authorizes the approved tasks as one batch unless the owner narrows it.
- Batch execution: run T01..Tn without per-task owner approval, verifying each task before the next. STOP and hand back before any contract (`hashrelation/`/OpenAPI) or schema/migration change or owner gate in `tasks.md`, and on a verifier FAIL/BLOCKED or a new season. Boundaries still apply.
- Verification tiers: S03 strict (implementer ≠ verifier, independent verifier plus an auditor, full regression, DB-level evidence); S04–S06 one agent end to end, then an independent diff review and full regression before the season closes (`docs/archive/s01-s06/Seasons.md` §2.5).
- On completion report: changed files, tests run and results, open risks, next action.
- Migrations or destructive tests need a verified safe target, a backup and explicit authorization; keep operational data continuous on promotion.

## I. Memory
- At the beginning, read MEMORY.md to understand the project's status and the decisions that have been made.
- When you finish a task, update it with: the current status, important decisions (and the reasons behind them), and mistakes to avoid.
- Keep it brief (maximum ~50 lines): summarize or remove information that is no longer useful.
- If something becomes a permanent rule, propose moving it to AGENTS.md instead of leaving it in the memory file.
- Never store sensitive data (keys, tokens, or personal information).

## Boundaries
- ALWAYS: read and analyze code, prepare plans, review diffs, run non-destructive checks and tests on the private test cluster.
- ALWAYS: update `Memory.md` upon completing each task.
- ASK FIRST: new dependencies or lockfile edits · creating/deleting a venv · schema changes or migrations · API contract changes · auth/authorization policy changes · moving important files · touching the `p2` database · merging into `main`.
- NEVER: commit or expose secrets (`.env`, `/home/gerar/p2-local/*.json`) · bypass authorization or weaken tenant isolation · alter production data without permission · rewrite ledger history · silently override conflicting requirements · treat archived specs as authority.

## Verification
- Done means evidence, not "code written": focused tests pass, plus backend/frontend regression, `pnpm build` and lint when touched.
- DB changes: migration applies on a disposable cluster and transactional/idempotency tests pass. API changes: contract test passes or the diff is approved.
- Security-relevant changes: tenant-isolation and authorization tests. Clean `git diff` limited to intended files. Manual evidence only where automation is unreasonable, and justified.
- **Never run pre-change full baselines:** Do not run full test suites before starting work. During implementation, run only targeted checks for the files being modified.
- **Run full layer suites only at the end, and only for touched layers:** At final verification, run the full suite **only** for the layers modified by the diff—skip `backend/tests/` completely if no backend code changed, skip `backend/sql_tests/` if no SQL/migration changed, and skip `frontend/` tests if no frontend code changed.
- **Run heavy suites sequentially, never in parallel:** When executing full suites (such as `pytest`), run them one at a time rather than concurrently with other test runners so CPU contention does not skew timing-sensitive probes.