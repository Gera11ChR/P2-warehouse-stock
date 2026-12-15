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
  alembic/        tenant migrations (0001–0031)      alembic_control/   control migrations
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

Then start the API (Swagger at `/docs` and `/redoc` is served only when `P2_ENV=development`):

```bash
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

`backend/scripts/dev-db.sh` can start a throwaway PostgreSQL 18 cluster with a `p2` database only; it does not create the control database.

### Frontend

```bash
cd frontend
pnpm install
pnpm dev                              # http://127.0.0.1:5173, proxies /api to 127.0.0.1:8000
```

`frontend/.env.example` documents optional overrides (`VITE_API_BASE_URL`, `DEV_API_PROXY_TARGET`, `DEV_SERVER_HOST`, `DEV_SERVER_PORT`); the defaults work for local development.

**LAN deployment** (operators on other devices, HTTPS, same origin): see [`deploy/lan/README.md`](deploy/lan/README.md).

### Tests and checks

```bash
cd backend && .venv/bin/python -m pytest tests/          # private disposable PostgreSQL cluster
cd backend && .venv/bin/python -m pytest tests/test_openapi_contract.py   # contract only
cd backend && .venv/bin/python -m mypy app
cd frontend && pnpm test && pnpm lint && pnpm build
```

Backend tests start their own disposable cluster and never touch a shared or operational database. Do not run migrations or destructive tests against an operational database without explicit authorization.

## Current status

- **S01** (identity, tenant isolation, authentication, RBAC, MFA) is `COMPLETED_APPROVED` by the owner (2026-11-17, D-136), merged into `main` and archived (D-138). **S02** is `IN_DISCOVERY` (D-139); **S03–S06** are `NOT_STARTED`. No functional task is authorized.
- Implemented domain: General, FO and Unidad inventory, transfers and returns, consumption (`seguimientos`) and Actividades, XLSX reports, auditing, users and permissions, platform administration.
- Last recorded S01 evidence (historical; re-run for current results): 1,479 backend and 50 SQL tests, 962 frontend tests, frozen API contract of 74 operations.
- Current state, decisions and known limitations: [`MEMORY.md`](MEMORY.md).

## Development workflow

- Functional changes follow spec-anchored SDD with OpenSpec (Constitution principle 2). Artifacts live in `openspec/changes/<change>/` (`proposal.md`, `spec.md`, `ears.md`, `plan.md`, `tasks.md`). The Season lifecycle (nine phases) and approval ledger are in [`docs/Seasons.md`](docs/Seasons.md) §2; the register is [`docs/seasontasks.md`](docs/seasontasks.md).
- **Owner approval is task by task:** implement one task → verify → report → stop → owner approval → next task. Approving a plan or `tasks.md` does not authorize every task (each change's `tasks.md` §1 execution protocol, e.g. the archived S01 [`tasks.md`](openspec/changes/archive/2026-11-s01-identidad-tenant-rbac/tasks.md)).
- Database-backed work goes Backend-First: database → backend/API → contract check → frontend. A change that alters no requirement, behavior, API contract, schema, permission or invariant may use a lighter path (Constitution principle 2).
- "Done" means evidence: focused tests plus regression, `pnpm build` and lint when touched, and a clean diff limited to intended files.
- Three Git worktrees: `P2` (`main`, stable), `P2-Implementations` (development), `P2-Test_Imp` (integration). Work reaches `main` only after validation and owner approval.

## Agents and skills

Agent definitions live in [`.opencode/agents/`](.opencode/agents/) (one file each, with least-privilege permissions); [`AGENTS.md`](AGENTS.md) is the shared instruction file (`CLAUDE.md` imports it). Do not duplicate their rules here.

- **Coordinator** (`coordinator`, primary) is the only agent that delegates. Flow: Coordinator → `planner` → owner approval when required → `implementer` (returns a dispatch plan) → specialists run by the Coordinator → `verifier` (independent, read-only; PASS / FAIL / BLOCKED) → Coordinator → owner approval. A failed verification goes back through an authorized correction and independent re-verification. A PASS is never owner approval. Trivial changes can skip `planner` and `implementer`; not every agent is needed every time.
- **Specialists:** backend `coder`, `tester`; frontend `state-agent`, `form-agent`, `ui-agent`, `ux-agent`; review and verification `arq-reviewer`, `auditor`, `dba-guard`, `sec-ops`, `qa-agent`. Authors and verifiers are kept separate.
- **Skills** ([`.opencode/skills/`](.opencode/skills/), tracked in `skills-lock.json`) are reusable procedures (for example `spec-driven-change`, `database-change-safety`, `regression-verification`). They never override governance or an agent's permissions.

## Documentation map

| Document | Role |
|---|---|
| [`docs/constitution.md`](docs/constitution.md) | Permanent invariants |
| [`AGENTS.md`](AGENTS.md) | Operational rules, commands, boundaries |
| [`MEMORY.md`](MEMORY.md) | Current state, decisions, pitfalls |
| `openspec/changes/<change>/` | Change-specific requirements, plan and tasks (`archive/` is historical) |
| [`docs/archive/s01-s06/`](docs/archive/s01-s06/) | Archived S01–S06 season roadmap, context and register (historical, not authoritative) |
| [`hashrelation/s01/t25/openapi.snapshot.json`](hashrelation/s01/t25/openapi.snapshot.json) | Frozen S01 HTTP contract |
| [`.opencode/agents/`](.opencode/agents/), [`.opencode/skills/`](.opencode/skills/) | Agent definitions and skills |

---

## Licencia

**Propietaria — Todos los derechos reservados.**

Copyright (c) 2026 Gerardo Chávez Rodríguez. Todos los derechos reservados.

Este software es propietario y no es software libre ni de dominio público. Gerardo Chávez Rodríguez es el autor y titular exclusivo de todos los derechos económicos y morales sobre el código fuente, binarios, arquitectura, modelos de base de datos (DDL/PL-pgSQL), interfaces y documentación, conforme a la Ley Federal del Derecho de Autor (LFDA) y la Ley Federal de Protección a la Propiedad Industrial (LFPPI) de México.

Queda estrictamente prohibida la copia, reproducción, modificación, explotación comercial, sublicenciamiento, cesión, arrendamiento, comunicación pública, descompilación o ingeniería inversa sin un acuerdo de licencia explícito firmado por el autor. La lógica de negocio y los algoritmos están protegidos como secretos industriales (LFPPI Arts. 82-84). El software se proporciona "AS IS" (tal cual), sin garantías, y la responsabilidad se excluye en la máxima medida permitida por la ley. Ley aplicable: leyes de los Estados Unidos Mexicanos; jurisdicción exclusiva de los tribunales federales de México.

Las copias distribuidas previamente bajo la Licencia MIT permanecen regidas por esa licencia.

Términos completos: [`LICENSE`](LICENSE).
