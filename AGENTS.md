# AGENTS.md — DMS-TELECOM (P2)

## Project Overview
DMS-TELECOM (P2) is a multi-tenant telecom inventory and material-traceability system: fiber-optic and other materials move from General/FO inventory to field Units under an auditable ledger. Spanish-speaking operators (Administrador, Supervisor, Técnico) run transfers, returns, consumption closures, Actividades and XLSX reports.

## Stack and Structure
- Backend `backend/`: Python ≥3.12, FastAPI, Pydantic v2, SQLAlchemy 2 (async, psycopg 3), Alembic, PostgreSQL/PL-pgSQL. Frontend `frontend/`: React 19, TypeScript, Vite 8, Tailwind 4, TanStack Query, Zod, Vitest, pnpm.
- Two database layers: one central control DB (identities, sessions, organizations, permissions, security audit; `alembic_control/`) and one independent operational DB per tenant (`alembic/`; stock logic in PL/pgSQL `fn_*`). Current tenant and control migration heads: see `MEMORY.md`.
- `backend/app/`: `auth/` sessions, MFA, RBAC · `control/` control DB · `tenancy/` per-tenant engine resolution · `provisioning/` tenant lifecycle · `services/` + `api/v1/` business logic and routes. `backend/tests/` pytest; `backend/sql_tests/` SQL suites; `backend/legacy/` historical tooling (do not extend).
- Authority: `docs/constitution.md` permanent invariants · `openspec/changes/<active>/` current change · `hashrelation/` frozen OpenAPI contract evidence · `.opencode/skills/` reusable procedures (they never override governance) · `pi` orchestrator/Coordinator, delegating directly to the worker models/platforms selected for each run · `MEMORY.md` current state. `README.md` is the onboarding and navigation guide, not an authority. Historical, not authoritative: `openspec/changes/archive/` (except the archived S01 change `2026-11-s01-identidad-tenant-rbac/`, which remains the approved identity, tenant, authentication, MFA and RBAC requirements baseline), `openspec/specs/`, `docs/archive/`, `openspec/openspec.yaml` (pre-S01). `docs/constitution.md` is the sole active governance document in `docs/`; the S01–S06 season/context documents (`Seasons.md`, `seasontasks.md`, `Structure.txt`, `Design Observation 2.txt`, `DMS_TELECOM_DEMO_VISUAL_OPCION_C.html`) are archived under `docs/archive/s01-s06/` (historical, not authoritative).

## Commands
- Python env per worktree: `<worktree>/backend/.venv` (git-ignored; `/home/gerar/P2` and `/home/gerar/P2-Implementations` each own one). Never run or reuse another worktree's venv or editable install. Create/sync with `cd backend && uv sync --locked --extra dev`; repeat after merges that change `pyproject.toml` or `uv.lock`. Never commit `.venv/` or `*.egg-info/`.
- Backend tests (private disposable PostgreSQL cluster, no shared DB touched): `cd backend && .venv/bin/python -m pytest tests/`; contracts only: `... -m pytest tests/test_openapi_contract*.py`.
- **Official runtime (HTTPS `:8443`):** `~/p2-local/launch_lan.sh` (`--check` syncs origins and certificate, **stops a running instance**, runs the checks and exits without restarting). It serves whatever is checked out in `/home/gerar/P2`, plus that worktree's built `frontend/dist`, against the operational databases. Never use `--force-ca`. Runbook: `deploy/lan/README.md`.
- **`backend/.env` conflict:** `start_lan.py` refuses to start (`dotenv_key_not_in_config`) if `/home/gerar/P2/backend/.env` defines an app key (`P2_*`, `ALLOWED_ORIGINS`) that is missing from `~/p2-local/lan.json`.
- Fallback/local dev only (loopback HTTP `:8000`): `/home/gerar/P2/backend/.venv/bin/python -B /home/gerar/p2-local/start_backend.py`. It also serves `/home/gerar/P2` against the operational DB `p2`, not this worktree's code.
- Frontend: `cd frontend && pnpm install && pnpm dev` (Vite :5173, proxies `/api` to 127.0.0.1:8000); `pnpm test` · `pnpm lint` · `pnpm build` (`tsc -b && vite build`).
- State: `git status --short && git diff --stat`.

## Conventions
- Language (Constitution principle 6): all **new** code comments, docstrings, governance documents, specs and agent instructions are English. Leave existing Spanish comments unchanged. Otherwise follow the surrounding file.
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
- Frozen HTTP contracts: `openapi.snapshot.json` under `hashrelation/` in `s01/t25`, `s02/t09`, `s03/t05`, `s06/t01` and `mud/t03`, checked by `backend/tests/test_openapi_contract*.py`. Each builds on earlier ones, so all are **active regression baselines, not obsolete code**: never edit, delete or archive them. They do not replace DB invariants, migrations or runtime authorization.
- Venv isolation is not database isolation: worktrees share PostgreSQL. Tests use the private disposable cluster; never run destructive tests or migrations against the operational `p2` DB without explicit authorization.

## Working Method

### Change process
- Investigate → plan nontrivial work → OpenSpec when required → clarify and get approval for consequential decisions → implement small changes → verify → integrate → promote to `main` only with owner approval.
- **When OpenSpec may be skipped** (Constitution principle 2): only if the change alters **none** of these six: a requirement, observable behavior, an API contract, the database schema, a permission, or a constitutional invariant. If any one changes, the OpenSpec cycle applies, however small the diff.
- OpenSpec artifacts: `proposal.md`, `spec.md`, `EARS.md`, `plan.md`, `tasks.md`.
- Database-backed features go Backend-First: DB → backend/API → contract check → frontend.
- **Orchestration:** `pi` (orchestrator/Coordinator) delegates directly to the worker models/platforms selected for the run. Each delegation carries a scoped `tasks.md` task, its requirements and acceptance criteria, and the skills to use from `.opencode/skills/`. Only `pi` delegates; workers never delegate further.
- **File ownership:** only one writer per file area at a time.
- **Dead code:** report it; never remove it without an approved task.
- **Platform permissions:** `AGENTS.md` and skills enforce nothing, so set enforced limits (block `.env` reads, repo-scoped access, read-only verification sessions) in whichever worker platform executes each run.
- **Independent verification:** run read-only verification in a **separate fresh session**, using a different model/session from the one that implemented the change. It returns PASS, FAIL or BLOCKED to `pi`. On FAIL: authorized correction, then re-verification in another fresh session. A PASS is never owner approval.

### Approval mode (the owner chooses per run)
- **Task by task:** implement one task → verify → report → stop → owner approval → next task.
- **Batch (Checkpoint AB):** one owner approval covers proposal, spec, `EARS.md`, plan and tasks, with every scenario/AC traced, and authorizes the approved tasks as one batch unless the owner narrows it. Verify each task before starting the next.
- If the owner has not chosen a mode, ask before the first task.
- **Stop gates in both modes:** stop and hand back before any contract (`hashrelation/`/OpenAPI) or schema/migration change, at any owner gate in `tasks.md`, and on a verifier FAIL or BLOCKED. Boundaries still apply.

### Context-window (`ctx`) rule for delegated models
- Above **50% `ctx`**, do not start another task. Stop and perform the session's **first compaction**, then continue.
- When that session reaches 50% `ctx` again, do **not** compact a second time. Stop, start a **new session**, and continue there with the next delegated task.
- `pi`, the orchestrator (Coordinator), hands the new session the exact scoped context it needs to verify the finished task and proceed with the next one, aligned with SDD (the active change's spec, plan and tasks).

### Verification tier (default)
- **Backend, auth, RBAC, permissions or migrations:** independent read-only verifier (never the implementer), full regression of the touched layers, and the DB, tenant-isolation and authorization checks that apply.
- **UI-only or docs-only:** targeted checks plus a diff review. No full suites.

### Git workflow (two worktrees)
- `/home/gerar/P2` (`main`): the official operative app on `:8443`. `/home/gerar/P2-Implementations`: development. `P2-Test_Imp` is retired; never reuse it.
1. Create `<impl-branch>` in `/home/gerar/P2-Implementations`; implement, verify and commit there.
2. For integration and manual testing, create `<impl-branch>Test` **from `main`** inside `/home/gerar/P2` and merge `<impl-branch>` into it. While it is checked out, `/home/gerar/P2` is the integration worktree of Constitution principle 4. Rebuild `frontend/dist` if the frontend changed.
3. **Warning:** on `<impl-branch>Test`, `:8443` still serves the **operational databases**. Any DB or migration change needs a verified backup or a disposable DB first, plus explicit authorization.
4. Stop for owner approval.
5. Once approved: merge into `main`, push only when explicitly authorized, delete the temporary branches if approved, and sync both worktrees to the exact same commit.

### Completion
- On completion report: changed files, tests run and results, open risks, next action.
- Migrations or destructive tests need a verified safe target, a backup and explicit authorization; keep operational data continuous on promotion.

## I. Memory
- At the beginning, read MEMORY.md to understand the project's status and the decisions that have been made.
- When you finish a task, update it with: the current status, important decisions (and the reasons behind them), and mistakes to avoid.
- Keep it compact (maximum ~50 readable lines; do not cram paragraphs onto one line). Move superseded entries and completed task logs to `docs/archive/` (for example `docs/archive/memory-history-2026-12.md`) and link to them.
- If something becomes a permanent rule, propose moving it to AGENTS.md instead of leaving it in the memory file.
- Never store sensitive data (keys, tokens, or personal information).

## Boundaries
- ALWAYS: read and analyze code, prepare plans, review diffs, run non-destructive checks and tests on the private test cluster.
- ALWAYS: update `MEMORY.md` upon completing each task.
- ASK FIRST: new dependencies or lockfile edits · creating/deleting a venv · schema changes or migrations · API contract changes · auth/authorization policy changes · moving important files · touching the operational databases (`p2`, `dms_control`) · merging into `main` · pushing · deleting branches or worktrees.
- NEVER: commit or expose secrets (`.env`, `/home/gerar/p2-local/*.json`) · bypass authorization or weaken tenant isolation · alter production data without permission · rewrite ledger history · silently override conflicting requirements · treat archived specs as authority.

## Verification
- Done means evidence, not "code written": focused tests pass, plus the checks required by the verification tier (Working Method); `pnpm build` and lint when frontend code changed.
- DB changes: migration applies on a disposable cluster and transactional/idempotency tests pass. API changes: `tests/test_openapi_contract*.py` pass or the diff is approved.
- Security-relevant changes: tenant-isolation and authorization tests. Clean `git diff` limited to intended files. Manual evidence only where automation is unreasonable, and justified.
- **Never run pre-change full baselines:** Do not run full test suites before starting work. During implementation, run only targeted checks for the files being modified.
- **Run full layer suites only at the end, and only for touched layers:** When the tier calls for full regression, run it at final verification and **only** for the layers modified by the diff—skip `backend/tests/` completely if no backend code changed, skip `backend/sql_tests/` if no SQL/migration changed, and skip `frontend/` tests if no frontend code changed.
- **Run heavy suites sequentially, never in parallel:** When executing full suites (such as `pytest`), run them one at a time rather than concurrently with other test runners so CPU contention does not skew timing-sensitive probes.