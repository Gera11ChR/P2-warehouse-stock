# Proposal — S03: Direct Unit Consumption, Folios & Activities

**Change ID:** `2026-12-s03-consumo-directo-folios` · **Status:** DRAFT, submitted for Checkpoint AB · **Tier:** STRICT (`docs/Seasons.md` §2.5)
**Governance:** Constitution v3 principles 2–5, `AGENTS.md`, `docs/Seasons.md` §0.4 and §5, owner decisions D1–D6 and #1–#7 (2026-12-08).
**Sources:** `docs/Design Observation 2.txt` (CONSUMO, ACTIVIDADES); `docs/Structure.txt` §4(C), §5.3.
**Companions:** `spec.md` (canonical), `ears.md` (derived), `plan.md`, `tasks.md`.

## 1. Motivation
Operators must create a *seguimiento* before they can close a consumption, and only the activity has a folio, issued at activity confirmation. S03 turns consumption into one direct, atomic, idempotent closure that issues a Unit consumption folio. Activities pick the consumed materials through a FOLIO selector.

## 2. Current state versus target
**Reuse (verified in code at `7eea0bf`):**
- the `seguimientos`/`seguimiento_items` tables (`NUMERIC(12,3)`);
- `fn_cerrar_seguimiento` patterns: `FOR UPDATE` locks in `material_id` order, 3-decimal validation, per-line audit, CONSUMO acta in the same transaction;
- `operaciones_idempotencia` with actor ownership (0017/0021);
- the append-only trigger `fn_bloquear_mutacion_ledger` (0022);
- `fn_crear_actividad`, its `R` folio and the activity XLSX;
- on-demand consumption XLSX from the acta snapshot (`/reportes/consumo?acta_id=`);
- `P2_REPORTES_TZ`;
- the S01 role matrix and Unit membership guard.

**Delta:**
- Closure: one SQL function closes a consumption directly (no `ABIERTA` row) under a mandatory idempotency key.
- Folios: a per-tenant `C` folio is stored in a new append-only table with frozen `valor_unitario`, and closed history is backfilled.
- API: folio list/detail endpoints; the create and agregar-todo routes are retired.
- Activities: they copy the folio price.
- Dates: business dates follow `P2_REPORTES_TZ`.
- UI: tab rename, "Cerrar consumo", FOLIO selector, SOLICITANTE(S).

## 3. Owner decisions recorded (2026-12-08)
- **D1** One atomic `fn_cerrar_consumo_directo` reuses the existing tables (`cantidad_tomada = cantidad_consumida`) and never creates `ABIERTA` rows. The create and agregar-todo routes are retired. Legacy close stays only to drain existing open records. No consumption reversal in S03.
- **D2** Per-tenant `C-0001` folio sequence under an advisory lock, in an append-only table. Closed records are backfilled in `closed_at` order from `seguimientos`. `R` folios and historical actas stay unchanged.
- **D3** Mandatory 1:1 activity↔folio. List all closed folios of the authorized Unit and default to the newest pending one. Registered folios are shown read-only with their `R` number.
- **D4** Quantities are `NUMERIC(12,3)`, repeated materials are rejected and quantity must be > 0. `valor_unitario` is frozen at closure and copied by activities. All dates derive from `P2_REPORTES_TZ`. Backfilled folios keep freeze-at-activity prices.
- **D5** XLSX is regenerated on demand (no job queue). Closure returns `folio` + `acta_id`, and an "Exportar acta" button exports that acta. An export failure never reverses stock.
- **D6** The role matrix is unchanged. Folio reads are guarded by `actividades.ver` + Unit membership. No new MFA step-up.
- **#1** A mandatory idempotency key on direct closure, stored in `operaciones_idempotencia`; formal requirement REQ-CDIR-005. **`[PLAN-P01]` decided (owner, 2026-12-08):** the required body field `clave_idempotencia` (existing agregar-todo convention); no HTTP `Idempotency-Key` header.
- **#2** "Agregar todo" adds lines with blank quantities.
- **#3** Accepted: no reversal in S03.
- **#4** XLSX unit × quantity totals are deferred to S04.
- **#5** `Consulta` is renamed `Inventario`; `Configuración` is kept.
- **#6** The S03 OpenAPI contract is frozen under `hashrelation/s03/`.
- **#7** `p2` is at `0032` and R1 is closed (ratified 2026-12-07); `0033` builds on it.

## 4. Scope
**In:**
- migration `0033`, i.e. the folio table, closure/folio functions, backfill and activity price copy;
- direct closure, folio list/detail and the retirement of two routes;
- consumption-report dates in `P2_REPORTES_TZ`;
- the S03 contract freeze;
- the Consumo and Actividades UI changes and the tab rename.

**Out:**
- consumption reversal, reopen, edit or delete;
- `TEAMS`/`DEVOL` semantics and the Unit inventory model;
- report templates and the XLSX field label and unit × quantity mapping (S04);
- new permissions or MFA scope;
- HTML sample folios and mocked data;
- metrics (S06).

## 5. Compatibility and risks
- **Contract break, by design:** routes are added and retired. The contract tests are red from T03 until the T05 freeze, while `hashrelation/s01/` and `s02/` stay byte-identical.
- **Backfilled folios:** they have no closure price (`valor_unitario` null) and, before `0020`, may have no acta. The UI hides "Exportar acta" when `acta_id` is null.
- **Existing `ABIERTA` records:** they stay closable via legacy close, which also issues a folio. Direct closures do not conflict with them.
- **Wrong closures:** they cannot be corrected in S03 (#3). This limitation is accepted.
- **Migration `0033`:** it locks consumption tables during the backfill. A real tenant needs an owner-approved write window.
- **Retry with an edited draft:** reusing a key returns the original result, so the frontend issues a new key whenever the draft changes.
