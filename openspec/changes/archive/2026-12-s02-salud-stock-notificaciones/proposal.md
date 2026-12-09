# Proposal — S02: Three-State Stock Health & Notifications

**Change ID:** `2026-12-s02-salud-stock-notificaciones` · **SDD phase:** 3 approved at Checkpoint A (D-142, 2026-12-02); 4 (Clarification) complete; Phase 5 `plan.md` approved for task decomposition (D-144); Phase 6 `tasks.md` submitted · **Season status:** `APPROVED_FOR_IMPLEMENTATION` (Checkpoint B approved, D-145)
**Governance:** `docs/constitution.md` v3 (D-137), `AGENTS.md`, `docs/Seasons.md` §4 (S02), owner decisions D-139 (scope, B4), D-140 (Q1–Q7) and D-141 (D1, A2, A3).
**Sources:** `docs/Design Observation 2.txt` lines 8–10, 21 (Notificaciones, Campana); `docs/Structure.txt` lines 32–34, 54, 95–114, 144–145, 183–235 (rule, lifecycle, bell; sample code is illustrative only); Option C HTML (bell/popover visuals only).
**Companions:** `spec.md` (canonical requirements), `ears.md` (derived). `plan.md` (approved for task decomposition, D-144); `tasks.md` (Phase 6, submitted for Checkpoint B).

## 1. Motivation
Operators see only an on/off "Alerta Stock" flag, and the frontend computes its own colour levels with a different threshold. There is no notification center. S02 adds one server-authoritative three-state stock classification and a tenant- and Unit-aware notification bell, without changing how stock moves.

## 2. Current state versus target

### 2.1 Existing functionality — reuse, do not rebuild (verified by static inspection, 2026-12-02)
- Minimums: `catalogo_materiales.stock_minimo` (INT, nullable, ≥ 0) applies to General and FO; Units use `COALESCE(equipo_material_config.stock_minimo_local, catalogo_materiales.stock_minimo)`. Balances: `stock_actual` NUMERIC(12,3), CHECK ≥ 0, in `inventario_almacen` (General sections), `inventario_fibra` (unified FO) and `inventario_equipos` (Units).
- API: General, FO and Unit inventory reads return `stock_minimo` and `alerta_stock = stock_actual <= stock_minimo` (false when the minimum is null), computed in `services/inventario.py`, `api/v1/fibra.py`, `api/v1/equipos.py`.
- Frontend: `utils/stockLevel.ts` derives `critical` (alert or stock ≤ 0), `low` (≤ 1.5 × minimum) and `normal`; the ALERTA STOCK column shows a red "Alerta Stock" badge; the "Alertas Stock" KPI counts `alerta_stock` rows.
- Transfers: `fn_procesar_movimiento` confirms `TEAMS` (General/FO → Unit) and `DEVOL` movements atomically and appends `auditoria_eventos` rows (`alerta_stock_minimo` in `detalles`); `fn_cancelar_movimiento` sets `CANCELADO` with a counter-transaction. Stock also changes through consumption closure, adjustments and FO loads; minimums change through catalog and Unit configuration edits (both already audited by triggers).
- Security (S01): session principal with tenant from `principal.organization_id`, default-deny permissions (`inv_general.ver`, `inv_fo.ver`, `unidad_inv.ver`, …), Unit scope by `equipos_integrantes.account_id`, OA transversal, CSRF on writes.

### 2.2 Pending change (S02 target)
- One server classification `CRITICO` / `BAJO` / `OPTIMO` (plus `SIN_MINIMO` when no minimum) returned with every inventory read and shown as a badge in the existing ALERTA STOCK column of General, FO and each Unit.
- Persistent critical-stock episodes (one per inventory record while critical) and one notification per episode; transfer notifications derived from confirmed `TEAMS` transfers into a Unit.
- Per-user read and delete state; 24-hour expiry; automatic resolution when stock leaves red.
- Notification bell with counter and popover in the top header (Option C position).

### 2.3 Demo-only (not evidence)
Option C and `Structure.txt` notifications are browser state with fixed accounts and timers; they are visual references only.

## 3. Owner decisions recorded (D-140, 2026-12-02)
Q1 one notification per critical episode, re-notified only after leaving and re-entering red; expiry never hides the real condition. Q2 explicit read before individual delete, per user. Q3 database-enforced deduplication; transfer notices for confirmed transfers into Units only; cancellation never silently erases a notice. Q4 zero minimum valid; null minimum unclassified with no notice; exact server decimals; frontend displays the server classification. Q5 notification-level authorization with the S01 model; permission changes apply to the next read. Q6 keep the shared catalog minimum and Unit overrides. Q7 tenant-local persistence of episodes and per-user state; confirmed transfers as the transfer source; audit separate.

Checkpoint A decisions (D-141, 2026-12-02): **D1 = M1** minimal PostgreSQL triggers record critical-stock transitions atomically (§5); **A2** records already critical are initialized at S02 activation and notified once, without invented historical timestamps; **A3** cancelled-transfer notifications are kept and show the current status "Cancelada".

## 4. Scope

### 4.1 In scope
Classification and its API field; badges in the three existing inventory views; episodes and their timing; critical-stock and transfer notifications; per-user read/delete; expiry; deduplication; RBAC/tenant visibility; notification API; bell, counter, popover; one tenant-database migration adding notification persistence.

### 4.2 Out of scope (unchanged)
Stock calculations, `fn_*` transaction logic, transfer/return/consumption/adjustment workflows, catalog and Unit minimum management, the audit ledger and its triggers, the "Alertas Stock" KPI definition, S06 metrics, replenishment, email/SMS/push, new permissions or RBAC matrix changes, returns (`DEVOL`) notifications, layout redesign.

## 5. Episode timing — approved mechanism (D1 = M1, D-141)
`spec.md` requires episode start and end to carry the time of the transaction that caused the transition (REQ-NOTIF-001) and to be atomic with it (REQ-NOPS-002). Opening the bell is not a valid start time (owner, Q7).

**Approved (M1):** one shared PL/pgSQL trigger function, attached
- `AFTER INSERT OR UPDATE OR DELETE` to the three inventory tables (`inventario_almacen`, `inventario_fibra`, `inventario_equipos`; deletion covers the physical FO record removal in migration 0027),
- `AFTER UPDATE` of `catalogo_materiales.stock_minimo` (reconciles every General, FO and override-less Unit record of that material),
- `AFTER INSERT OR UPDATE OR DELETE` of `equipo_material_config.stock_minimo_local`.

It opens or closes episodes in the same transaction, is idempotent, does not raise on duplicates, writes no audit rows, and changes no `fn_*`, service, workflow or existing audit trigger; it follows the existing trigger pattern on these tables. Exact attachment details belong to `plan.md`.

**Rejected:** M2 (explicit calls in every mutation path: modifies existing transaction functions, and a missed path silently loses episodes), reconciliation on read (inaccurate start times), and any scheduler, broker or external service. Deactivating a material or a Unit hides its notifications (REQ-NOTIF-004).

## 6. Compatibility and risks
- **API:** additive only — a new `estado_stock` response field on existing inventory reads and three new notification operations. `alerta_stock` keeps its exact meaning. The frozen S01 snapshot (`hashrelation/s01/t25/`) stays untouched; S02 freezes its own snapshot under `hashrelation/s02/` after an owner-approved contract diff, and a separate S02 contract test (`tests/test_openapi_contract_s02.py`) checks the live export against it; the S01 contract tests stay anchored to the S01 evidence (D-144).
- **UI behavior change (approved by Q4):** today a zero-stock row with no minimum shows red and rows up to 1.5 × minimum show amber; after S02 the server rule applies (amber up to 1.25 × minimum, no colour without a minimum).
- **Database:** one migration (next free revision, 0032) adds notification tables and, under M1, the trigger function; downgrade removes them without touching existing data. Applied per tenant through the existing migration process; requires owner approval at plan time.
- **RBAC:** no new permission; routes register in the existing route-permission map with the existing read permissions (any one suffices; a tenant user holding none receives 403, D-144) and filter per notification; the S01 permission matrix and its test stay unchanged.
- **Load:** under M1, each stock or minimum write adds one indexed episode lookup in the same transaction.
- **Activation (A2):** records already critical when the migration runs get one episode each, started at the activation transaction's time and marked as initialized at activation (their true start is unknown and is not backdated), and one notification each (REQ-NOPS-004).
- **Cancelled transfers (A3):** the notice stays and shows "Cancelada" (REQ-NOTIF-007).

## 7. Artifacts and gates
Checkpoint A: approved by the owner on 2026-12-02 (D-142), with D1, A2 and A3 resolved (D-141). Phase 4 complete. Phases 4–6 and any implementation need separate authorization.
