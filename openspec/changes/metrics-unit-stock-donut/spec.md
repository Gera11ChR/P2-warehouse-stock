# Spec — metrics-unit-stock-donut

Authority: `docs/constitution.md`; S06 metrics behaviour (`openspec/changes/archive/2026-12-s06-metricas-analiticas/`)
is the historical baseline being amended here. Requirement IDs: `MUD-*`.

## Decisions (LOCKED by owner at SPEC GATE, 2026-12-18)

| # | Locked choice |
|---|---------------|
| D1 | **A** — extend `GET /metricas/estado-stock` with optional `scope`/`equipo_id` (same params, defaults and `_autorizar_scope` as `cobertura`/`valor-categoria`); response gains `equipo_id` + `alertas`. SPA ships in lockstep. |
| D2 | **A** — Unidad minimum = `COALESCE(equipo_material_config.stock_minimo_local, catalogo_materiales.stock_minimo)` (same rule as the Unidad inventory route, `equipos.py:153`). |
| D3 | **A** — stored zero balances (`inventario_equipos.stock_actual = 0`) are counted; catalog materials with no `inventario_equipos` row are not (no position). Donut `total + sin_minimo` may exceed the Unidad inventory row count. |
| D4 | **A** — order CRITICO → BAJO → `descripcion` A–Z → `origen` → `almacen_id` → `material_id`, done in SQL. |
| D5 | Confirmed — `sin_minimo` stays a separate count, outside the three slices and never in `alertas` (both scopes). |
| D6 | **B** — the scrollable alert list is embedded INSIDE the existing `Estado de stock (General / FO)` card, beside the donut/summary counts, wrapping/stacking underneath on narrow/mobile widths with no horizontal overflow. No separate card. `Valor por categoría (MXN)` keeps grid cell 2 on both tabs (zero shift). ~~No alert list on `Por Unidad (7 días)`.~~ **Owner live-check amendment 2026-12-18:** the same embedded list also appears inside `Estado de stock (Unidad)` (MUD-005, AC-004.5). |
| D7 | **A** — one row per classified position (General section or FO); list length equals CRITICO + BAJO counts. |
| — | Contract artifact folder: `hashrelation/mud/t03/`. |

## Requirements and scenarios

### MUD-001 Unidad-scoped stock state (backend)
WHEN a caller requests `GET /api/v1/metricas/estado-stock?scope=unidad&equipo_id=<id>`, THE system SHALL classify every
`inventario_equipos` position of that Unidad whose material is active with `fn_estado_stock(stock_actual,
COALESCE(stock_minimo_local, stock_minimo))` [D2] and return counts per CRITICO/BAJO/OPTIMO, `sin_minimo`, `total`
(classified positions excluding SIN_MINIMO) and percentages computed in PostgreSQL.
- AC-001.1 Response `scope="unidad"`, `equipo_id=<id>`, `estados` always has 3 items in order CRITICO, BAJO, OPTIMO.
- AC-001.2 A position with `stock_minimo_local` set is classified against it, ignoring the catalog minimum; with it
  NULL the catalog minimum applies [D2-A].
- AC-001.3 After `PATCH /equipos/{id}/inventario/{material_id}` raises/lowers `stock_minimo_local` so the position
  becomes OPTIMO, the next call counts it in OPTIMO and no longer in CRITICO/BAJO, and it leaves `alertas`.
- AC-001.4 Stored zero balances are counted (CRITICO when a minimum exists) [D3-A].
- AC-001.5 Positions of other Unidades, General, FO and inactive materials never affect the result.
- AC-001.6 Unidad without positions: `total=0`, `sin_minimo=0`, each `cantidad=0`, `porcentaje=null`, `alertas=[]`.

### MUD-002 Scope parameters and authorization
THE `estado-stock` route SHALL accept `scope` (`general_fo` default | `unidad`) and `equipo_id` (int > 0) and apply
the existing `_autorizar_scope` rules unchanged.
- AC-002.1 No params → identical counts/percentages to today; `scope="general_fo"`, `equipo_id=null`.
- AC-002.2 `scope=general_fo&equipo_id=…` → 422; `scope=unidad` without `equipo_id` → 422; invalid scope → 422.
- AC-002.3 `scope=unidad` requires `unidad_inv.ver`; `general_fo` requires `inv_general.ver` + `inv_fo.ver`; else 403.
- AC-002.4 SZ/TC not assigned to the Unidad → same 403/404 as `cobertura`; admin on unknown Unidad → 404.
- AC-002.5 Tenant resolved only from the session; a Unidad id from another tenant yields 404, never data.
- AC-002.6 Read-only: no writes, no audit rows, no idempotency rows.

### MUD-003 Alert list payload
THE response SHALL include `alertas`: one item per classified position in CRITICO or BAJO with
`{estado, origen, almacen_id, material_id, descripcion}`, ordered CRITICO, BAJO, `descripcion`, `origen`,
`almacen_id`, `material_id` [D4, D7].
- AC-003.1 `count(alertas where estado=X) == estados[X].cantidad` for X ∈ {CRITICO, BAJO}.
- AC-003.2 No OPTIMO or SIN_MINIMO item ever appears.
- AC-003.3 Present for both scopes (`origen` GENERAL/FO for `general_fo`, UNIDAD for `unidad`).

### MUD-004 Por Unidad tab shows the Unidad donut (frontend)
WHEN the `Por Unidad (7 días)` tab is active, THE page SHALL NOT render `Estado de stock (General / FO)` and SHALL
render `Estado de stock (Unidad)` fed by `estado-stock?scope=unidad&equipo_id=<selected>`.
- AC-004.1 On entering the tab the first active Unidad (current default, e.g. `PARTNER 2017`) is selected and its
  donut loads without user action.
- AC-004.2 Changing the dropdown refetches and redraws for the new Unidad; no General/FO request is used.
- AC-004.3 The donut keeps the three slices CRITICO/BAJO/OPTIMO with the same colors/legend as General/FO, plus
  `Posiciones clasificadas` and the SIN_MINIMO note.
- AC-004.4 Users without `inv_general.ver`+`inv_fo.ver` (only the Unidad tab) now also see the Unidad donut.
- AC-004.5 **Owner live-check amendment 2026-12-18:** the card embeds the same alert list as MUD-005 (same component, markup, classes, layout and
  empty text), fed by the same `estado-stock?scope=unidad&equipo_id=<selected>` response as the donut, so changing
  the Unidad updates both. Loading/error/empty states reuse `Consulta`/`SinDatos`.

### MUD-005 Alert list inside the Estado de stock card (frontend; both tabs per live-check amendment)
WHEN either tab is active, THE page SHALL render, INSIDE the active `Estado de stock (General / FO)` or
`Estado de stock (Unidad)` card and beside its donut + summary counts, a vertically scrollable list of that
response's `alertas` [D6-B; Unidad added by the owner live-check amendment 2026-12-18].
No new card and no new grid cell are created.
- AC-005.1 Row markup is strictly: color square (`#EF4444` for CRITICO, `#F59E0B` for BAJO — the existing `ESTADOS`
  palette) + description text, plus an `sr-only` label `Crítico` / `Bajo`. No SKU, no stock/minimum numbers, no
  section/origin tag, no percentage, no MXN.
- AC-005.2 Order exactly as returned (CRITICO block first, then BAJO); the client never re-sorts or re-classifies.
- AC-005.3 List container is `max-h-[22rem] overflow-y-auto` (vertical scroll inside the card); the page does not grow
  with the list length.
- AC-005.4 Empty `alertas` → text exactly `Sin materiales en alerta`. Loading/error come from the same single
  `estado-stock` request as the donut.
- AC-005.5 The donut, legend, `Posiciones clasificadas` and SIN_MINIMO note of the card are unchanged; on widths where
  donut + list do not fit side by side (incl. mobile <768px) the list wraps underneath, with no horizontal overflow
  and long descriptions wrapping.
- AC-005.6 ~~On `Por Unidad (7 días)` the alert list is NOT rendered.~~ **Owner live-check amendment 2026-12-18:** on `Por Unidad (7 días)` the
  same list is rendered inside `Estado de stock (Unidad)` for the selected Unidad (see AC-004.5); AC-005.1–005.5
  apply unchanged.

### MUD-006 Untouched areas
- AC-006.1 `Valor por categoría (MXN)` is completely untouched: `ValorCategoriaContenido`, its props and markup,
  `GET /metricas/valor-categoria`, `ValorCategoriaOut`, its known right-edge clipping, AND its grid position — it stays
  in grid cell 2 on BOTH tabs (`General / FO (30 días)` and `Por Unidad (7 días)`), zero shift (diff check + test
  asserting card order) [D6-B].
- AC-006.2 `Cobertura` card, its endpoint and the login flow are unchanged.

## Contract gate (owner approval of the frozen diff required at T03)
Under D1-A the live OpenAPI changes: operation `GET /api/v1/metricas/estado-stock` gains 2 query parameters;
schema `EstadoStockOut` changes (`scope` enum `general_fo|unidad`, `+equipo_id`, `+alertas`); schema
`EstadoStockAlertaOut` is added. Counts: operations 81→81 (1 existing changed), paths 62→62, schemas 105→106.
Files that change/are added:
- NEW `hashrelation/mud/t03/{openapi.export.json, openapi.snapshot.json, t03.contract-diff.json, t03.approval.json,
  t03.artifacts.sha256}` (diff against `hashrelation/s06/t01/openapi.snapshot.json`).
- NEW `backend/tests/test_openapi_contract_mud.py` (integrity, approved diff reconstructs live export, s01–s06 hashes).
- EDIT `backend/tests/test_openapi_contract_s06.py`: the live-export equality moves to the new test; s06 artifacts
  stay byte-identical and are pinned as historical (same pattern S06 applied to S03).
- UNCHANGED: `hashrelation/s01/t25/*`, `s02/t09/*`, `s03/t05/*`, `s06/t01/*`.
