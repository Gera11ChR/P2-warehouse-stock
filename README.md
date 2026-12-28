# DMS-TELECOM (P2)

Multi-tenant telecom inventory and material-traceability system. Fiber-optic and other materials move from General / FO inventory to field Units under an auditable ledger. Operators (Administrador, Supervisor, Técnico) run transfers, returns, consumption closures, Actividades and XLSX reports in a Spanish-language console.

> This README is an onboarding and navigation guide. It is **not** a governance authority: rules live in the documents listed in the [Documentation map](#documentation-map).

## Architecture

```text
React 19 + Vite (TypeScript, TanStack Query, Zod, Tailwind 4)
        │  /api/v1 · session cookie + X-CSRF-Token
FastAPI + Pydantic v2 (authentication, MFA, RBAC, tenant resolver)
        ├── control database (PostgreSQL): identities, sessions, organizations,
        │   permissions, security audit
        └── one operational database per tenant (PostgreSQL + PL/pgSQL `fn_*`):
            inventory, ledger, movements, consumption, reports
```

- **PostgreSQL is the authority** for stock and persisted valuations; Python and React only compute display values. Balances never go negative.
- Transfers, returns and consumption closure are single atomic, idempotent transactions; `auditoria_eventos` is append-only.
- Identity comes only from the server session; the tenant is resolved only from the session's organization. Authorization is default-deny and server-side, with MFA step-up for privileged operations.
- UI labels are Spanish (`Unidad`, `Inventario FO`, `Confirmar Transferencia`); technical values (`TEAMS`, `DEVOL`), API paths and database names are not translated.

Full invariants: [`docs/constitution.md`](docs/constitution.md) and [`AGENTS.md`](AGENTS.md).

## Stack and layout

- **Backend:** Python ≥ 3.12, FastAPI, Pydantic v2, SQLAlchemy 2 (async, psycopg 3), Alembic, PostgreSQL, openpyxl (XLSX templates). Versions: [`backend/pyproject.toml`](backend/pyproject.toml), locked in `backend/uv.lock`.
- **Frontend:** React 19, TypeScript, Vite 8, Tailwind 4, TanStack Query, Zod, Vitest, pnpm. Versions: [`frontend/package.json`](frontend/package.json).

```text
backend/
  app/            auth/ control/ tenancy/ provisioning/ services/ api/v1/ schemas/ models/ templates/
  alembic/        tenant migrations                  alembic_control/   control migrations
  tests/          pytest suite                       sql_tests/         SQL suites (pytest)
frontend/src/     pages/ components/ hooks/ services/ schemas/ auth/ layouts/
docs/  openspec/  hashrelation/  .opencode/ (agents, skills)  AGENTS.md  MEMORY.md
```

## Local setup

**Prerequisites:** Python 3.12+ with [uv](https://docs.astral.sh/uv/); PostgreSQL 18 (the version the repository scripts target); Node.js `^20.19.0 || >=22.12.0` (Vite 8 engine requirement) with pnpm.

### Backend

```bash
cd backend
uv sync --locked --extra dev          # creates backend/.venv
cp .env.example .env                  # set P2_ENV=development and the two database URLs
```

`P2_ENV` is mandatory (`development` or `production`). `P2_DATABASE_URL` points to a tenant database and `P2_CONTROL_DATABASE_URL` to the control database; never commit real credentials. The control database, the first Platform Admin and the tenants are created with the local provisioning CLI:

```bash
.venv/bin/python -m app.provisioning --help
# subcommands: init-control, create-platform-admin, provision-tenant, adopt-tenant,
#              activate-org-admin, migrate, recover-admin, run-requests
```

Then start the API for local development (loopback only; Swagger at `/docs` and `/redoc` is served only when `P2_ENV=development`):

```bash
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

`backend/scripts/dev-db.sh` can start a throwaway PostgreSQL 18 cluster with a `p2` database only; it does not create the control database.

### Frontend

Local development only (loopback):

```bash
cd frontend
pnpm install
pnpm dev                              # http://127.0.0.1:5173, proxies /api to 127.0.0.1:8000
```

`frontend/.env.example` documents optional overrides (`VITE_API_BASE_URL`, `DEV_API_PROXY_TARGET`, `DEV_SERVER_HOST`, `DEV_SERVER_PORT`); the defaults work for local development.

### Running the application: official port `:8443`

The operative application runs over **HTTPS on port `8443`**, with the API and the built frontend on the same origin, from the `main` worktree (`/home/gerar/P2`):

```bash
~/p2-local/launch_lan.sh              # sync origins and certificate, then (re)start
~/p2-local/launch_lan.sh --check      # same sync and checks; stops a running instance and does not restart it
```

The wrapper and its private configuration live outside Git. Installation and device setup: [`deploy/lan/README.md`](deploy/lan/README.md).

> **`backend/.env` conflict:** the launcher (`backend/scripts/start_lan.py`) refuses to start if `backend/.env` defines an application key (`P2_*`, `ALLOWED_ORIGINS`) that is missing from `~/p2-local/lan.json`. Add the key to `lan.json` or remove it from `.env`.

| Port | Started by | Use |
|---|---|---|
| **`8443`** (HTTPS) | `~/p2-local/launch_lan.sh` | **Official** operative application |
| `8000` (HTTP) | `~/p2-local/start_backend.py` or `uvicorn` | Local development and fallback, loopback only |
| `5173` (HTTP) | `pnpm dev` | Local frontend development, loopback only |

`start_backend.py` also uses the operational database; use your own `uvicorn` and database for development.

### Tests and checks

```bash
cd backend && .venv/bin/python -m pytest tests/          # private disposable PostgreSQL cluster
cd backend && .venv/bin/python -m pytest tests/test_openapi_contract*.py  # contracts only
cd backend && .venv/bin/python -m mypy app
cd frontend && pnpm test && pnpm lint && pnpm build
```

Run full suites only for the layers you changed, one at a time ([`AGENTS.md`](AGENTS.md), Verification). Backend tests start their own disposable cluster and never touch a shared or operational database. Do not run migrations or destructive tests against an operational database without explicit authorization.

## Current status

Implemented domain: General, FO and Unidad inventory, transfers and returns, direct consumption and Actividades, XLSX reports, stock metrics, auditing, users and permissions, platform administration.

Live status, migration heads, decisions and known pitfalls are kept only in [`MEMORY.md`](MEMORY.md).

## Development workflow

- Functional changes follow spec-anchored SDD with OpenSpec (Constitution principle 2). Artifacts live in `openspec/changes/<change>/` (`proposal.md`, `spec.md`, `EARS.md`, `plan.md`, `tasks.md`). OpenSpec may be skipped only when a change alters no requirement, observable behavior, API contract, database schema, permission or constitutional invariant.
- **The owner chooses the approval mode for each run:** task by task (stop for approval after every task) or batch (Checkpoint AB, one approval for the planned tasks). Both stop at contract changes, schema or migration changes, owner gates and a verifier FAIL or BLOCKED. Details, including the 50% context-window (`ctx`) rule for delegated models: [`AGENTS.md`](AGENTS.md), Working Method.
- Database-backed work goes Backend-First: database → backend/API → contract check → frontend.
- "Done" means evidence: focused tests, the checks required by the verification tier in [`AGENTS.md`](AGENTS.md), and a clean diff limited to intended files.
- The S01–S06 season lifecycle and register are historical, not authoritative: [`Seasons.md`](docs/archive/s01-s06/Seasons.md), [`seasontasks.md`](docs/archive/s01-s06/seasontasks.md).

**Two Git worktrees:** `/home/gerar/P2` (`main`, operative application) and `/home/gerar/P2-Implementations` (development).

1. Create `<impl-branch>` in `P2-Implementations`; implement, verify and commit.
2. For integration and manual testing, create `<impl-branch>Test` from `main` in `P2` and merge `<impl-branch>` into it. `:8443` still uses the operational databases there, so DB or migration changes need a verified backup or a disposable database first.
3. Stop for owner approval.
4. Merge into `main`, push only when authorized, delete temporary branches if approved, and sync both worktrees to the same commit.

## Agents and skills

Agent definitions live in [`.opencode/agents/`](.opencode/agents/) (one file each, with least-privilege permissions); [`AGENTS.md`](AGENTS.md) is the shared instruction file (`CLAUDE.md` imports it). Do not duplicate their rules here.

- **Coordinator** (`coordinator`, primary) is the only agent that delegates. Flow: Coordinator → `planner` → owner approval when required → `implementer` (returns a dispatch plan) → specialists run by the Coordinator → `verifier` (independent, read-only; PASS / FAIL / BLOCKED) → Coordinator → owner approval. A failed verification goes back through an authorized correction and independent re-verification. A PASS is never owner approval. Changes that qualify for the OpenSpec exception can skip `planner` and `implementer`; not every agent is needed every time.
- **Specialists:** backend `coder`, `tester`; frontend `state-agent`, `form-agent`, `ui-agent`, `ux-agent`; review and verification `arq-reviewer`, `auditor`, `dba-guard`, `sec-ops`, `qa-agent`. Authors and verifiers are kept separate.
- **Skills** ([`.opencode/skills/`](.opencode/skills/), tracked in `skills-lock.json`) are reusable procedures (for example `spec-driven-change`, `database-change-safety`, `regression-verification`). They never override governance or an agent's permissions.

## Documentation map

| Document | Role |
|---|---|
| [`docs/constitution.md`](docs/constitution.md) | Permanent invariants |
| [`AGENTS.md`](AGENTS.md) | Operational rules, commands, boundaries |
| [`MEMORY.md`](MEMORY.md) | Current state, decisions, pitfalls |
| `openspec/changes/<change>/` | Change-specific requirements, plan and tasks (`archive/` is historical) |
| [`docs/archive/s01-s06/`](docs/archive/s01-s06/) | Archived S01–S06 roadmap ([`Seasons.md`](docs/archive/s01-s06/Seasons.md)), register ([`seasontasks.md`](docs/archive/s01-s06/seasontasks.md)) and context (historical, not authoritative) |
| [`hashrelation/`](hashrelation/) | Frozen OpenAPI contracts, all active regression baselines (list in [`AGENTS.md`](AGENTS.md)) |
| [`docs/archive/`](docs/archive/) | Other historical documents, including past `MEMORY.md` logs (not authoritative) |
| [`.opencode/agents/`](.opencode/agents/), [`.opencode/skills/`](.opencode/skills/) | Agent definitions and skills |

---

## Licencia

**Propietaria — Todos los derechos reservados.**

Copyright (c) 2026 Gerardo Chávez Rodríguez. Todos los derechos reservados.

Este software es propietario y no es software libre ni de dominio público. Gerardo Chávez Rodríguez es el autor y titular exclusivo de todos los derechos económicos y morales sobre el código fuente, binarios, arquitectura, modelos de base de datos (DDL/PL-pgSQL), interfaces y documentación, conforme a la Ley Federal del Derecho de Autor (LFDA) y la Ley Federal de Protección a la Propiedad Industrial (LFPPI) de México.

Queda estrictamente prohibida la copia, reproducción, modificación, explotación comercial, sublicenciamiento, cesión, arrendamiento, comunicación pública, descompilación o ingeniería inversa sin un acuerdo de licencia explícito firmado por el autor. La lógica de negocio y los algoritmos están protegidos como secretos industriales (LFPPI Arts. 82-84). El software se proporciona "AS IS" (tal cual), sin garantías, y la responsabilidad se excluye en la máxima medida permitida por la ley. Ley aplicable: leyes de los Estados Unidos Mexicanos; jurisdicción exclusiva de los tribunales federales de México.

Las copias distribuidas previamente bajo la Licencia MIT permanecen regidas por esa licencia.

Términos completos: [`LICENSE`](LICENSE).
