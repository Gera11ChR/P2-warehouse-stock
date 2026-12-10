# Plan — S02: Three-State Stock Health & Notifications

**Change ID:** `2026-12-s02-salud-stock-notificaciones` · **SDD phase:** 5 (Planning) — approved for task decomposition (D-144); Checkpoint B open until `tasks.md` is approved · **Season status:** `APPROVED_FOR_IMPLEMENTATION` (Checkpoint B approved, D-145)
**Implements:** `spec.md` v1.1 (Checkpoint A approved, D-142). **Governance:** Constitution v3, `AGENTS.md`, `docs/Seasons.md` §2.2, decisions D-139–D-142 and D-143 (Phase 5 authorization).
**Separation rule:** this file defines *how*; it adds no requirement. Where it fixes a `[PLAN-Pnn]` parameter it says so. Tasks come in Phase 6 (`tasks.md`), each needing its own owner authorization.
**Review:** an independent read-only feasibility review by the Codex session (via Herdr) was run on the first draft. Its ten findings were verified against the code and are incorporated (§10).

## 1. Sequencing (backend-first)
1. **Database** — migration 0032 and the tenant revision pin (§2).
2. **Backend** — `estado_stock` on inventory reads, notification service and three endpoints (§3).
3. **Contract** — export, owner-approved diff, freeze under `hashrelation/s02/` (§4).
4. **Frontend** — badges from `estado_stock`, bell with counter and popover (§5).
5. **Verification and acceptance** (§6), then integration in `P2-Test_Imp` and promotion only with owner approval.

## 2. Database — migration `0032_salud_stock_notificaciones.py` (`down_revision = "0031"`)
Tenant operational database only; the control database is untouched. Identifiers follow the existing Spanish schema convention. `app/revision.py` `EXPECTED_TENANT_REVISION` moves to `"0032"` in the same task: the migration runner and provisioning fail closed on any other revision (REQ-MIGR-004).

### 2.1 Classification function (single implementation of REQ-HEALTH-001/002)
`fn_estado_stock(p_stock NUMERIC, p_minimo INTEGER) RETURNS TEXT`, `IMMUTABLE`, `PARALLEL SAFE`:
`NULL` minimum → `'SIN_MINIMO'`; `p_stock <= p_minimo` → `'CRITICO'`; `p_stock <= p_minimo * 1.25` → `'BAJO'`; else `'OPTIMO'`. All operands NUMERIC (exact). Both the triggers and every backend read use this one function.

### 2.2 Tables
**`stock_episodios_criticos`** (REQ-NOTIF-001–003, REQ-NOPS-004)
| Column | Type | Notes |
|---|---|---|
| `id` | BIGSERIAL PK | notification reference |
| `origen` | TEXT NOT NULL CHECK IN (`'GENERAL'`, `'FO'`, `'UNIDAD'`) | |
| `origen_id` | INTEGER NOT NULL | `almacen_id` (General), `0` (FO, single unified inventory), `equipo_id` (Unit) |
| `material_id` | INTEGER NOT NULL | FK `catalogo_materiales.id_lista` (RESTRICT; catalog rows are only soft-deleted) |
| `iniciado_en` | TIMESTAMPTZ NOT NULL | transaction timestamp `now()`, the clock `auditoria_eventos.created_at` uses |
| `cerrado_en` | TIMESTAMPTZ NULL | NULL while open |
| `inicializado_en_activacion` | BOOLEAN NOT NULL DEFAULT false | A2 marker; never backdated |

- Unique partial index `ux_episodio_abierto (origen, origen_id, material_id) WHERE cerrado_en IS NULL` (REQ-NOTIF-002).
- Index on `iniciado_en`.
- No FK to inventory tables, because records can be deleted while the episode history is kept.

**`notificaciones_estado_usuario`** (REQ-NOTIF-008/009)
| Column | Type | Notes |
|---|---|---|
| `account_id` | UUID NOT NULL | central account, same cross-database reference style as `equipos_integrantes.account_id` (0031) |
| `tipo` | TEXT NOT NULL CHECK IN (`'STOCK'`, `'TRANSFERENCIA'`) | |
| `ref_id` | BIGINT NOT NULL | episode id or `movimientos_cabecera.id` |
| `leida_en` | TIMESTAMPTZ NULL | |
| `eliminada_en` | TIMESTAMPTZ NULL | CHECK `eliminada_en IS NULL OR leida_en IS NOT NULL` (read-before-delete enforced by the database) |

PK `(account_id, tipo, ref_id)`. Transfer notifications need no table (§3.3).

### 2.3 Reconciliation function `fn_s02_reconciliar_episodio(p_origen TEXT, p_origen_id INT, p_material_id INT)`
1. Reads, in fresh statements, the record's current `stock_actual` (absent if deleted) and its applicable minimum: catalog for General/FO, `COALESCE(stock_minimo_local, stock_minimo)` for Units.
2. If the record exists and `fn_estado_stock(...) = 'CRITICO'`, it runs `INSERT ... ON CONFLICT (origen, origen_id, material_id) WHERE cerrado_en IS NULL DO NOTHING`.
3. Otherwise it runs `UPDATE ... SET cerrado_en = now() WHERE <key> AND cerrado_en IS NULL`.

It is idempotent, never raises on duplicates, writes no audit row, and touches no other table.

### 2.4 Triggers — deferred to commit, so only the transaction's final state counts (D1 = M1)
All five are `CREATE CONSTRAINT TRIGGER ... AFTER ... DEFERRABLE INITIALLY DEFERRED FOR EACH ROW`. They fire at commit, after every statement of the transaction, so transient states inside one transaction never become episodes. Example: `PATCH /fibra/{id}` updates the catalog minimum and then adjusts the stock (`api/v1/fibra.py:198–217`). Repeated invocations for the same record at commit all see the same final state and are idempotent.

| Table | Event | Lock taken first | Reconciles |
|---|---|---|---|
| `inventario_almacen` | INSERT, DELETE, UPDATE OF `stock_actual` | material lock **shared** | `('GENERAL', almacen_id, material_id)` |
| `inventario_fibra` | same | material lock **shared** | `('FO', 0, material_id)` |
| `inventario_equipos` | same | material lock **shared** | `('UNIDAD', equipo_id, material_id)` |
| `catalogo_materiales` | UPDATE OF `stock_minimo` | material lock **exclusive** | every General, FO and Unit record of the material, read after the lock |
| `equipo_material_config` | INSERT, DELETE, UPDATE OF `stock_minimo_local` | material lock **exclusive** | `('UNIDAD', equipo_id, material_id)` |

- **Material lock:** `pg_advisory_xact_lock[_shared](hashtext('s02:material'), material_id)`, released at commit.
- **Wrapper functions:** they only map `NEW`/`OLD` to the lock and the reconcile call.
- **Unchanged:** no `fn_*`, service, workflow or existing audit trigger changes.

### 2.5 Concurrency and transactional consistency (REQ-NOTIF-002, REQ-NOPS-002)
- **Atomicity:** transitions are written in the causing transaction's commit phase. A rollback (including a failed deferred trigger) removes the change and the transition together.
- **Duplicates:** prevented by the partial unique index plus `ON CONFLICT DO NOTHING`.
- **Stock versus minimum write skew:** minimum edits take the exclusive lock and stock writers the shared lock for the same material, so they serialize. After waiting, READ COMMITTED statements read the other transaction's committed values. This also covers a concurrent first transfer that inserts a new Unit row the minimum edit could not see: its shared lock waits for the edit, then it reads the new minimum.
- **Stock writers among themselves:** shared locks don't conflict with each other, and same-row writes are already serialized by the existing row locks of the `fn_*` functions. Lock order inside those functions (for example, cancellation updates the Unit before the origin) is therefore irrelevant to S02.
- **Deadlock analysis:**
  - Minimum edits touch one material per transaction (one catalog row via `PATCH`, or one Unit override). No `fn_*` locks catalog rows.
  - So a stock transaction holding shared locks never waits for a resource that a waiting minimum edit holds, and no cycle forms.
  - Tests with two connections verify this for: transfer, cancellation, return, consumption closure and FO adjustment, each against a catalog-minimum or Unit-override edit (§6).
- **Assumption:** a transaction that changes minimums of several materials at once would make lock order matter. If such a path is added later, it must take the material locks in ascending `material_id` order.

### 2.6 Activation (A2, REQ-NOPS-004) without a write gap
In `upgrade()`, in this order, inside the migration transaction:
1. `LOCK TABLE inventario_almacen, inventario_fibra, inventario_equipos, catalogo_materiales, equipo_material_config IN SHARE ROW EXCLUSIVE MODE`. This blocks concurrent writes and allows reads until commit.
2. Create the function, tables and triggers.
3. One `INSERT ... SELECT` creates an open episode with `iniciado_en = now()` and `inicializado_en_activacion = true` for every record currently `CRITICO` (via `fn_estado_stock`).
4. Commit, which releases the locks. No write can fall between the backfill snapshot and the triggers taking effect.

### 2.7 Downgrade
Drop the triggers, wrapper functions, `fn_s02_reconciliar_episodio`, `fn_estado_stock` and both tables. No existing table or row changes; notification state is disposable (REQ-NOPS-004). Move `EXPECTED_TENANT_REVISION` back to `"0031"` with the code rollback.

### 2.8 Tenant isolation and privileges
- **Per-tenant application:** the migration runs in each tenant database through the existing `python -m app.provisioning migrate`. New tenants get it at provisioning (head = `EXPECTED_TENANT_REVISION`).
- **Default privileges:** `app/provisioning/grants.py` gives the runtime role (`dms_*_rt`) DML, sequence `USAGE/SELECT` and function `EXECUTE`. Its default privileges apply to objects created by the configured owner in `public`, and the runner migrates as that owner (`provisioning/service.py:475–491`).
- **Explicit rollout check:** after migrating a tenant, verify the runtime role's privileges on the two tables, the sequence and the functions. If they are missing, re-run the existing idempotent grants routine before allowing traffic. No new grant code is written.
- **Separation from the audit ledger:** the ledger tables stay append-only; S02 never writes them.

### 2.9 Load
- **Inventory writes:** one shared advisory lock plus one indexed insert or update per affected record, at commit.
- **Catalog minimum edits:** reconcile each record of that material; the count is bounded by the number of sections and Units.

## 3. Backend

### 3.1 Stock state on reads (REQ-HEALTH-004, REQ-NAPI-001)
- **Response field:** add `estado_stock: Literal["CRITICO", "BAJO", "OPTIMO", "SIN_MINIMO"]` to `SeccionStockOut`, `InventarioEquipoOut`, `FibraStockOut` and `FibraMaterialOut` (`app/schemas/inventario.py`).
- **Where it is computed:** in SQL with `func.fn_estado_stock(stock_actual, <applicable minimum>)` in the existing queries:
  - `services/inventario.py:stock_seccion`
  - `api/v1/fibra.py` (list, and the single-material response after `PATCH`)
  - `api/v1/equipos.py` (the minimum is already `stock_minimo_efectivo`)
- **Unchanged:** `alerta_stock` and every other field stay as they are.

### 3.2 Notification module
- **Files:** `app/models/notificacion.py` (the two tables), `app/schemas/notificacion.py`, `app/services/notificaciones.py`, `app/api/v1/notificaciones.py`. Register the router in `app/main.py` with the standard `authorize` dependency.
- **Output:**
  - `NotificacionOut`: `id` (str), `tipo` (`"STOCK_CRITICO"` | `"TRANSFERENCIA"`), `origen` (label), `descripcion` (str | None; material short description, stock only), `cancelada` (bool; transfers only), `emitida_en` (datetime), `leida` (bool).
  - `NotificacionesOut`: `total` (int), `items` (list).
- **Content limit:** nothing else is returned (REQ-NSEC-005).
- **Identifiers:** `s-<episode id>` and `t-<movement id>`, validated by pattern. Anything malformed is "not found".

### 3.3 Visible-notification predicates (one service function)
The function takes an optional single identifier. For an action the identifier filter is applied **before** any limit, so an item pushed out of the 50-item list is still authorized correctly.

Inputs come from the session only: `principal.account_id`, `principal.permissions`, and `equipos_visibles(actor_ctx, session)` from `app/security.py`, which gives the assigned Units or all of them for OA (REQ-NSEC-001–003).

**Stock part:**
- **Episodes:** open episodes with `iniciado_en > now() - interval '24 hours'` (REQ-NOTIF-005).
- **Joins:** the catalog (must be `is_active`), plus `secciones` (active, General origins) or `equipos` (active, Unit origins) (REQ-NOTIF-004).
- **Origin filter:** General needs `inv_general.ver`, FO needs `inv_fo.ver`, a Unit needs `unidad_inv.ver` and the Unit in the visible set.
- **Label:** the section name, "Inventario FO", or the Unit name.

**Transfer part:**
- **Driven by the movement header:** `movimientos_cabecera` with `tipo_movimiento = 'TEAMS'`, `destino_equipo_id IS NOT NULL` and `estado IN ('CONFIRMADO', 'CANCELADO')`. The destination Unit comes from the header, and `cancelada = (estado = 'CANCELADO')` (REQ-NOTIF-006/007).
- **Confirmation time:** the earliest `auditoria_eventos.created_at` with `tipo_accion = 'TEAMS_TRANSFERENCIA'` and `detalles->>'movimiento_id' = cabecera.id::text`. The comparison is on text, so malformed historical payloads can't break the query. The audit trail is read, never written. The 24-hour window applies to this time.
- **Joins:** `equipos` must be active.
- **Visibility:** the destination Unit must be in the visible set and the caller must hold `unidades.ver`, the permission `GET /api/v1/equipos/{id}` uses, i.e. "authorized to view the destination Unit" (Q5). `DEVOL` and drafts are never matched.

**Both parts:**
- **Per-user state:** left-join `notificaciones_estado_usuario` for the caller; exclude `eliminada_en IS NOT NULL`, and set `leida = leida_en IS NOT NULL`.
- **Result:** ordered by `emitida_en DESC`, `total` = full count, list items capped at `[PLAN-P02]` = 50.

### 3.4 Endpoints (`[PLAN-P03]`) and authorization
| Method and path | Behavior |
|---|---|
| `GET /api/v1/notificaciones` | §3.3 for the caller (REQ-NAPI-002) |
| `POST /api/v1/notificaciones/{notificacion_id}/leida` | If the id is visible: upsert the state row with `leida_en = COALESCE(leida_en, now())`. Idempotent; returns the item (REQ-NAPI-003). |
| `DELETE /api/v1/notificaciones/{notificacion_id}` | If visible and read: set `eliminada_en = now()`, return 204. If unread: `BusinessRuleError` code `NOTIFICACION_NO_LEIDA` (409, standard envelope) (REQ-NAPI-004). |

- **Not visible, expired or nonexistent:** the same 404 (REQ-NSEC-004).
- **Route registration:** the three routes go in `ROUTE_PERMISSIONS` (`app/auth/permissions.py`) with the existing read permissions `{inv_general.ver, inv_fo.ver, unidad_inv.ver, unidades.ver}`. `authorize()` grants access on **any** one of them, so the authorization code itself doesn't change. A principal with none of them gets the standard 403; this includes PA, which also has no tenant. There is no new permission, and per-item filtering (§3.3) does the rest.
- **Tests:** the S01 matrix test is unaffected; the route-inventory test covers the new routes.
- **CSRF:** enforced for POST and DELETE by `get_principal` (`app/auth/principal.py:214`), as for every S01 write (REQ-NSEC-004).
- **Tenant:** resolved fail-closed by `get_session` (REQ-NSEC-003).
- **No audit:** no audit events are written for these actions (REQ-NOTIF-010).

### 3.5 Retention
Closed episodes and state rows are kept: they are small, and there is no scheduler (REQ-NOPS-001). Purging is out of scope for S02.

## 4. Contract freeze (REQ-NAPI-005)
1. Export with the existing `backend/scripts/export_openapi.py`, and diff against `hashrelation/s01/t25/openapi.candidate.json`, which equals the S01 snapshot.
2. **Expected diff:** the `estado_stock` property on four schemas, three new operations and their two schemas.
3. **Owner approval stop:** you approve the exact diff.
4. **Freeze:** write `hashrelation/s02/<freeze task id>/openapi.snapshot.json`, plus its `.sha256` file and the diff record.
5. **Tests:**
   - **S01 artifact tests stay anchored to `hashrelation/s01/t25`**: the diff evidence, counts and hashes are historical.
   - **Only the live-export test changes:** `test_AC_RBAC_011_1_real_offline_export_matches_candidate` moves into a new `tests/test_openapi_contract_s02.py`, which compares the live export with the S02 snapshot and checks the approved S02 diff classification.
   - **Integrity check:** `hashrelation/s01/t25/` must be byte-identical (sha256 before and after).
6. **Afterwards:** the frontend starts only against the frozen contract.

## 5. Frontend (Option C, no redesign)
- **Types:** add `estado_stock` to the inventory types (`src/types.ts`) and the Zod schemas that parse them.
- **`src/utils/stockLevel.ts`:** becomes a pure mapping from server state to display level: `CRITICO` → critical, `BAJO` → low, `OPTIMO` → normal, `SIN_MINIMO` → none. The 1.5× and stock ≤ 0 client rules are removed (REQ-HEALTH-004).
- **Badges:** the ALERTA STOCK cell in `InventoryTable.tsx`, `EquipoInventoryTable.tsx` and `pages/FibraOptica.tsx` shows Crítico (red) / Bajo (amber) / Óptimo (green) / "—". Columns and order are unchanged (REQ-HEALTH-005).
- **Unchanged:** the "Alertas Stock" KPI.
- **Data layer:**
  - `src/services/notificaciones.ts` (existing `api.ts` client, which carries CSRF)
  - `src/schemas/notificacion.ts` (Zod)
  - `src/hooks/useNotificaciones.ts` (TanStack Query, `refetchInterval` `[PLAN-P01]` = 60 000 ms, refetch on window focus)
  - mark-read and delete mutations that invalidate the notification query key (`hooks/queryKeys.ts`)
  - the existing transfer-confirmation mutation also invalidates it (REQ-NOTIF-012)
- **Bell:** `src/components/NotificationBell.tsx` in `Header.tsx`, left of the user menu, rendered only for principals with an organization.
  - **Counter:** red badge showing `total`.
  - **Popover:**
    - Title "Centro de Alertas".
    - Stock items "<origen>: <descripción>"; transfer items "Transferencia a <Unidad>" with a "Cancelada" chip when cancelled.
    - Relative emission time and an unread marker.
    - A "Leída" action, and a trash button titled "Borrar notificación" that is disabled until the item is read.
    - Empty state "Sin notificaciones pendientes" (REQ-NOTIF-011).

## 6. Verification and acceptance coverage
Backend and SQL tests run on the private disposable PostgreSQL cluster (`tests/conftest.py`), using real accounts (`tests/helpers/authenticated.py`). Frontend tests use Vitest.

| Test file (planned) | Covers |
|---|---|
| `tests/test_s02_estado_stock.py` | AC-HEALTH-001.1–003.2 on `fn_estado_stock` and the three read APIs; AC-HEALTH-004.1; AC-HEALTH-006.1 |
| `tests/test_s02_episodios.py` | AC-NOTIF-001.1–001.5 (transfer, minimum change, continuing, resolution, FO record deletion); **combined minimum-and-stock change in one transaction produces only the final-state transition**; AC-NOTIF-002.1; **two-connection concurrency matrix**: transfer, cancellation, return, consumption closure and FO adjustment, each against a catalog-minimum edit, a Unit-override edit, and a first transfer into a Unit (no deadlock, correct final episodes); AC-NOPS-002.1 (rollback) |
| `tests/test_s02_notificaciones_api.py` | AC-NOTIF-003–011: content, resolution, 24 h boundary (episode and audit timestamps set in test data), multi-line and `DEVOL` transfers, "Cancelada", per-user read and delete, unread delete. Also an action on an item beyond the 50-item cap; AC-NOTIF-010.1 (audit and acta row counts unchanged); AC-NSEC-001–005 incl. 403 for a principal without read permissions; AC-NAPI-001–004. **Explicit REQ-NOTIF-004 deactivation cases:** material `is_active = false` and Unit `is_active = false` hide their notifications, and reactivation within 24 h shows them again. |
| `tests/test_migracion_0032.py` | AC-NOPS-004.1 (upgrade and downgrade on a disposable tenant, existing data identical); AC-NOPS-004.2 (activation episodes, marker, one notification each, no re-notification); a writer blocked during the upgrade is reconciled by the triggers after commit; tenant revision pin `0032` accepted by the runner and provisioning |
| runtime-role case (extend the existing runtime-privilege tests) | triggers and endpoints work as `dms_*_rt` on a migrated tenant; the ledger stays append-only |
| `tests/test_openapi_contract_s02.py` | AC-NAPI-001.1, AC-NAPI-005.1; the S01 contract tests are unchanged and pass |
| `src/**/__tests__` | AC-HEALTH-004.2, AC-HEALTH-005.1, AC-NOTIF-011.1, AC-NOTIF-012.1 |
| regression | AC-NOPS-003.1: full backend, SQL and frontend suites, `pnpm lint` and `build`; AC-NOPS-001.1: the suites run without network access |

## 7. Plan parameters fixed here
- `[PLAN-P01]`: 60 s refresh interval, plus refresh on load, on window focus and after the user's own confirmed transfer.
- `[PLAN-P02]`: at most 50 items per list response; `total` is exact.
- `[PLAN-P03]`: the three paths in §3.4.

## 8. Risks and stop rules
| Risk | Mitigation |
|---|---|
| A deferred trigger error aborts the commit of a stock transaction | Idempotent writes only; the concurrency and path matrix in §6; any failure is a stop, never a workaround in `fn_*` |
| Deadlock between material locks and existing row locks | Analysis in §2.5 plus the two-connection matrix; stop and report if reproduced |
| Brief write block while migration 0032 runs per tenant | Run in an owner-approved maintenance window; the lock is held only for the migration transaction |
| Runtime role lacks privileges on new objects | Explicit rollout check; existing grants routine |
| Transfer timing depends on `detalles.movimiento_id` | Written by `fn_procesar_movimiento` for every line; text comparison; covered by tests |
| Contract drift | Owner-approved diff; S01 artifacts hash-checked and untouched |
| Visible UI change (thresholds, no colour without a minimum) | Approved by Q4; documented in `proposal.md` §6 |

**Owner approval stops** (ASK FIRST in `AGENTS.md`):
- applying migration 0032 to any non-disposable database
- the contract diff
- creating or changing venvs
- integration in `P2-Test_Imp`
- promotion to `main`

## 9. Rollback
- **Database:** `alembic downgrade 0031` per tenant (§2.7), together with the code rollback that restores `EXPECTED_TENANT_REVISION = "0031"`.
- **Backend and frontend:** revert the S02 commits.
- **Contract:** remove `tests/test_openapi_contract_s02.py` and restore the moved live-export test. The S01 artifacts were never modified.

## 10. Technical review record (Codex via Herdr, 2026-12-02; read-only)
| # | Finding (severity) | Verified | Disposition |
|---|---|---|---|
| 1 | Catalog-trigger lock order vs cancellation updating the Unit first can deadlock (HIGH) | yes (`0027` cancellation order) | Per-record locks replaced by one material lock (shared/exclusive) taken at commit (§2.4–2.5) |
| 2 | A concurrent first Unit row is invisible to a catalog edit (HIGH) | yes (by analysis) | Same material lock serializes them (§2.5) |
| 3 | Transient states inside one transaction (FO `PATCH`: catalog, then stock) (HIGH) | yes (`fibra.py:198–217`) | Deferred constraint triggers reconcile the final state (§2.4) |
| 4 | Backfill/trigger write gap during migration (HIGH) | yes (by analysis) | `LOCK TABLE ... SHARE ROW EXCLUSIVE` before backfill (§2.6) |
| 5 | Tenant revision pinned at `0031` (HIGH) | yes (`app/revision.py`) | Pin moves to `0032` with the migration (§2) |
| 6 | `authorize()` rejects routes absent from `ROUTE_PERMISSIONS`; CSRF is in `get_principal` (HIGH) | yes (`security.py:94–117`, `principal.py:214`) | Routes go in `ROUTE_PERMISSIONS` with any-of read permissions; no authorization-code change (§3.4) |
| 7 | Default privileges depend on the migrating owner (MEDIUM) | yes (`grants.py`) | Explicit rollout check plus existing grants routine (§2.8) |
| 8 | Unguarded JSON cast of `movimiento_id` (MEDIUM) | yes | Header-driven query with text comparison (§3.3) |
| 9 | Action authorization must not depend on the capped list (MEDIUM) | yes | Identifier filter before the limit (§3.3) |
| 10 | Retargeting `ROOT` breaks S01 evidence tests (MEDIUM) | yes (`test_openapi_contract.py`) | S01 tests stay anchored; new S02 contract test (§4) |
