# Plan — S03: Direct Unit Consumption, Folios & Activities

**Change ID:** `2026-12-s03-consumo-directo-folios` · **Status:** DRAFT, submitted for Checkpoint AB · **Implements:** `spec.md` v1.0
**Rule:** this file defines *how*; it adds no requirement. `[PLAN-Pnn]` marks a technical parameter fixed here.

## 1. Sequencing (backend-first)
DB `0033` (§2) → backend/API (§3) → contract freeze `hashrelation/s03/` (§4) → frontend (§5) → verification (§6) → integration in `P2-Test_Imp` → `main` with owner approval only.

## 2. Database — `0033_consumo_directo_folios.py` (`down_revision = "0032"`)
Tenant database only. `app/revision.py` `EXPECTED_TENANT_REVISION = "0033"` changes in the same task (REQ-COPS-003).

**2.1 Table `consumo_folios`** (append-only; trigger `fn_bloquear_mutacion_ledger`, as in 0022/0029):

| Column | Type / rule |
|---|---|
| `id` | serial PK |
| `folio_num` | INT NOT NULL, `> 0`, UNIQUE |
| `seguimiento_id` | INT NOT NULL UNIQUE, FK `seguimientos` RESTRICT |
| `equipo_id` | INT NOT NULL, FK `equipos` RESTRICT |
| `acta_id` | INT NULL, FK `actas_reportes` RESTRICT (null for pre-0020 closures) |
| `fecha_cierre` | TIMESTAMPTZ NOT NULL (copied from `closed_at`) |
| `materiales` | JSONB NOT NULL: `[{material_id, codigo, descripcion, u_m, cantidad_consumida, valor_unitario}]`, ordered by `material_id`, lines with consumption > 0; `valor_unitario` is null on backfilled folios |
| `created_at` | TIMESTAMPTZ default `now()` |

Index `(equipo_id, folio_num DESC)` for the list.

**2.2 Folio allocation is split from the folio insert.** A folio number exists before it is written into any immutable record.
- **`fn_siguiente_folio_consumo() RETURNS INT`** (internal) takes `pg_advisory_xact_lock(<private key 33-000000001>)` `[PLAN-P02]` and returns `COALESCE(MAX(folio_num), 0) + 1`, the `R` folio pattern.
- The lock is held until commit, so it serializes folio writers. Callers take it only after their stock locks and stock checks.
- **The `consumo_folios` row** is inserted afterwards, by the caller, with the known `folio_num` and `acta_id`. `materiales` comes from `seguimiento_items` joined to `catalogo_materiales`, freezing the current `valor_unitario`.

**2.3 `fn_cerrar_consumo_directo(p_equipo_id, p_items JSONB, p_usuario, p_observaciones, p_clave, p_zona) RETURNS JSONB`.** It reuses the 0027 `fn_cerrar_seguimiento` code paths, in this order:
1. Claim `operaciones_idempotencia` (`tipo_operacion = 'CONSUMO_DIRECTO'`, `clave`, `actor`), following 0021. An existing key raises `IDEMPOTENT_REPLAY`; another actor's key raises 409. Replay itself is resolved in the API (§3), which checks the Unit.
2. Validate per REQ-CDIR-002: active Unit, non-empty array, distinct `material_id`, active material, `NUMERIC > 0`, `= ROUND(x, 3)`.
3. Lock this Unit's `inventario_equipos` rows (`ORDER BY material_id FOR UPDATE`), then check each balance. A missing row counts as 0, and any shortfall raises (full rollback). Lock order versus movements: see §7.
4. Insert `seguimientos` (`estado = 'CERRADA'`, `fecha = (now() AT TIME ZONE p_zona)::date`, `closed_at = now()`) and `seguimiento_items` with `cantidad_tomada = cantidad_consumida`. Decrement each balance.
5. `v_folio := fn_siguiente_folio_consumo()`.
6. Write one `SEGUIMIENTO_CERRADO` audit per line (0027 `detalles` keys plus `folio`).
7. Insert the CONSUMO acta snapshot (0027 shape plus `folio`) and its `ACTA_CONSUMO_GENERADA` audit.
8. Insert the `consumo_folios` row with `v_folio` and the new `acta_id`.
9. Store `{seguimiento_id, equipo_id, folio_num, acta_id}` in `operaciones_idempotencia.resultado` and return it.

The existing CHECK and partial unique index (one `ABIERTA` per Unit) allow inserting a `CERRADA` row directly, so an open legacy record does not block direct closure.

**2.4 Legacy close and activities** (new definitions in 0033; applied revisions are untouched).
- **`CREATE OR REPLACE fn_cerrar_seguimiento`:** the same body, but after its stock loop and before the acta it calls `fn_siguiente_folio_consumo()`, adds `folio` to the acta snapshot, and inserts the `consumo_folios` row after the acta (REQ-CDIR-007). Its per-line audit is unchanged.
- **`CREATE OR REPLACE fn_crear_actividad`:**
  - require a `consumo_folios` row for the closure of the same Unit (always present after the backfill);
  - in the material snapshot, use `COALESCE(folio.valor_unitario, catalog.valor_unitario)` per line (REQ-ACTV-002).
- **`CREATE OR REPLACE fn_actividad_pendiente`:** the retained `GET .../actividades/pendiente` route still calls it, so it uses the same `COALESCE` price. Its return type is unchanged and the price stays non-null.
- **Left in place, unused by routes:** `fn_crear_seguimiento` and `fn_agregar_todo_seguimiento`.

**2.5 Backfill.**
1. `LOCK TABLE seguimientos, consumo_folios IN EXCLUSIVE MODE`.
2. For each `CERRADA` record ordered by `(closed_at, id)`, insert a folio with consecutive numbers, `acta_id` from `actas_reportes` (`tipo = 'CONSUMO'`), and `materiales` from the lines and catalog with `valor_unitario = NULL`.
3. Verify that the folio count equals the `CERRADA` count, otherwise raise.

No other table is written.

**2.6 Downgrade.** Restore the 0027 `fn_cerrar_seguimiento` and the 0029 `fn_crear_actividad`/`fn_actividad_pendiente` verbatim, then drop the new functions, trigger and table. It exists for disposable clusters; the rollout rule is §8.

**2.7 Runtime privileges (revision-aware).** No new role. Today `grants.py` grants ordinary DML on all tables, narrows each table in `LEDGER_TABLES` to `SELECT, INSERT`, and raises if a listed table is missing. Adding `consumo_folios` to that list unconditionally would break grants on tenants before `0033` (legacy adoption at `0031`). Instead:
- `grants.py` narrows `consumo_folios` to `SELECT, INSERT` only when `to_regclass('public.consumo_folios')` finds the table;
- migration `0033` narrows the existing runtime roles (`dms_*_rt`) itself, so an upgrade is safe before grants run again.

Verify both paths: an upgrade from `0032` to `0033`, and provisioning (grants applied at the legacy revision, then migrated, and on a fresh tenant).

## 3. Backend / API
- **`POST /api/v1/equipos/{equipo_id}/consumos`**:
  - permission `consumo.operar` and Unit membership;
  - body `ConsumoDirectoCreate {items: [{material_id, cantidad_consumida}], observaciones?}` (`extra="forbid"`) plus a required `clave_idempotencia` field of 1–100 chars;
  - responses: `201 ConsumoDirectoOut {folio, folio_num, acta_id, seguimiento_id, equipo_id, fecha_cierre, materiales}`; replay `200` with the same body (agregar-todo replay pattern); error codes as in the existing closure.
  - On replay, both the pre-check and the `IDEMPOTENT_REPLAY` race re-read verify that the stored `equipo_id` equals the path Unit before returning the original result. A mismatch returns 409 without disclosing the result.
  - The handler passes `REPORTES_TZ` as `p_zona`.
- **`GET /api/v1/equipos/{equipo_id}/folios`** (`actividades.ver` and membership):
  - returns `[{folio, folio_num, seguimiento_id, acta_id, fecha_cierre, fecha (local date in REPORTES_TZ), actividad: {actividad_id, folio} | null}]`, newest first.
- **`GET /api/v1/equipos/{equipo_id}/folios/{folio_num}`**:
  - returns stored `materiales` and header through a new `FolioMaterialOut` with `valor_unitario: float | None` and a nullable `acta_id` (the existing activity material DTO requires a number, so it is not reused);
  - a folio of another Unit gives 404 (REQ-CSEC-002).
- **Retired routes:** `POST /equipos/{id}/seguimientos` and `POST .../agregar-todo`. They are removed from the router and `ROUTE_PERMISSIONS`. Kept: list/get seguimientos and `POST .../seguimientos/{id}/cerrar` (legacy drain, response unchanged).
- **Activities:** `POST /actividades` stays keyed by `seguimiento_id`. `GET .../actividades/pendiente` keeps its contract, and the UI no longer calls it. Both change behavior only in SQL (§2.4).
- **Consumption reports only** (`tipo = 'CONSUMO'`):
  - `desde`/`hasta` compare `created_at` with local-midnight bounds in `REPORTES_TZ` (`>= timezone(zona, desde::timestamp)` and `< timezone(zona, hasta::timestamp + 1 day)`, exclusive upper bound), the pattern `reportes_actividades` already uses;
  - `fecha_documento` converts to `REPORTES_TZ` (REQ-COPS-002);
  - delivery (`ENTREGA`) report semantics and all templates are unchanged.
- **New routes in `ROUTE_PERMISSIONS`:** existing permissions only; the role matrix is unchanged (D6).

**`[PLAN-P01]` decided (owner, 2026-12-08):** the mandatory key travels as the required body field `clave_idempotencia` (the existing agregar-todo convention); no HTTP `Idempotency-Key` header. It is stored in `operaciones_idempotencia`.

## 4. Contract freeze (REQ-COPS-004)
- Export the live OpenAPI and diff it against `hashrelation/s02/t09/` snapshot. Expected diff: +3 operations, −2 operations and their schemas.
- After the owner approves the exact diff, write `hashrelation/s03/t05/` (snapshot, diff record, `.sha256`) and `tests/test_openapi_contract_s03.py`.
- The live-export comparison moves from the S02 test to the S03 test; the S01/S02 historical checks stay.
- The contract tests are expected to be red from T03 to T05.

## 5. Frontend
- **Tabs** (`pages/InventarioPorEquipos.tsx`): `Inventario`, `Configuración`, `Consumo`, `Actividades`; the tab `value`s are unchanged.
- **Consumo** (`SeguimientoNuevaListaForm` → direct form; `SeguimientoPanel`):
  - submit "Cerrar consumo" behind a `ConfirmDialog`;
  - inputs `step=0.001`;
  - `calcularAgregarTodo` sets `cantidad: ''`;
  - one `crypto.randomUUID()` key per draft, regenerated on any edit and after success;
  - a new `useCerrarConsumo` hook, `src/services/` call and Zod schema;
  - on success, a notice with the folio and an **Exportar acta** button (`/reportes/consumo?acta_id=…&formato=normal|extenso` via the existing export helper, with an error toast and retry).
  - While an `ABIERTA` record exists, `SeguimientoCierreForm` still shows above the form (drain).
- **Actividades** (`ActividadesPanel`, `ActividadesMaterialesConsumidos`, `ActividadesFormulario`):
  - a FOLIO `<select>` at the upper right of the table, filled by `GET /folios`, labelled `C-0088 · 22/10/2026`, defaulting to the newest folio with `actividad = null`;
  - the table shows `GET /folios/{n}` lines;
  - for a registered folio, show "Actividad registrada — Folio R0012" and disable the form;
  - label **SOLICITANTE(S)** and the exact placeholder;
  - the payload field stays `clientes`.

## 6. Verification (STRICT, `Seasons.md` §2.5)
DB-level evidence on the private disposable cluster:
- full rollback on any invalid line;
- concurrent overspend (two sessions);
- same-key concurrent and serial replay, with the Unit check on both replay paths;
- another actor's key;
- folio present in audit, acta and folio row with the same number;
- concurrent direct closure against legacy drain and multi-origin `TEAMS`/`DEVOL` (deadlock check, §7);
- runtime ACLs after upgrade and after provisioning (§2.7);
- folio uniqueness and contiguity under concurrent closures and after a rollback;
- backfill order and counts;
- append-only rejection on `consumo_folios`;
- legacy drain issues a folio;
- activity price source (frozen vs backfilled);
- late-night timezone dating;
- upgrade/downgrade and the revision pin.

API tests:
- the role matrix (Técnico, Supervisor default/granted, admin, non-member);
- a crafted folio of another Unit → 404;
- retired routes absent;
- cross-tenant isolation through the existing tenancy fixtures.

Frontend tests: Vitest for AC-CUI-*. Then full regression, mypy, lint and build. The implementer is never the verifier.

## 7. Risks and stop rules
- **Lock order (decided at T02, owner 2026-12-08):** all functions that touch Unit balances acquire the affected `inventario_equipos` rows in one canonical order — a deduplicated `SELECT … WHERE (material_id, equipo_id) IN (…) ORDER BY material_id ASC, equipo_id ASC FOR UPDATE` (`inventario_equipos` has no surrogate `id`; the second key is `equipo_id`) — **before** any warehouse-row lock. `fn_cerrar_consumo_directo`, `fn_cerrar_seguimiento`, `fn_procesar_movimiento` and `fn_cancelar_movimiento` all follow it. The pre-lock added to the movement functions is `CREATE OR REPLACE`d in `0033` and preserves the original line-processing order and `auditoria_eventos` order; only lock acquisition moves. A T02 probe showed the reverse-order multi-origin `TEAMS`+`DEVOL` scenario deadlocking when movements locked by origin first, so a deadlock in the concurrency tests is still a STOP and report.
- **Backfill on a large history:** a single statement under `EXCLUSIVE` lock. Applying it to a real tenant needs an owner-approved write window.
- **Legacy close in flight during `0033` (found at T01):** a legacy `fn_cerrar_seguimiento` call already executing (old body) when the migration takes its `EXCLUSIVE` lock commits afterwards and leaves a `CERRADA` row with no folio, without error; the count check cannot catch it. Rollout rule: **stop the old backend and drain its sessions before migrating**, then assert no `CERRADA` row lacks a folio. This is a rollout precondition, not a code defect.
- **Unmappable record** (a `CERRADA` row without `closed_at`): the migration raises and stops. No guessing (`Seasons.md` §0.4).
- **S02 stock-health triggers:** direct closures update `inventario_equipos`, so the existing deferred triggers fire. The S02 episode tests must stay green.

## 8. Rollback (single rollout rule)
Before `0033` reaches a real tenant: revert the branch. Once it does, recovery is forward-only: the backfill and any legacy or direct closure have issued folios, so downgrading would drop them. Folio rows are never deleted.
