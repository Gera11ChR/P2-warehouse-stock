# Proposal — metrics-unit-stock-donut

Status: SPEC GATE LOCKED 2026-12-18 (D1-A, D2-A, D3-A, D4-A, D5, D6-B, D7-A). Branch `feat/metrics-unit-stock-donut` at `fbcda24`.

## Why
On `Métricas` → `Por Unidad (7 días)` the card `Estado de stock (General / FO)` is still rendered, so an operator
looking at a Unidad sees warehouse-wide data. Root causes (verified):
- Backend: `GET /api/v1/metricas/estado-stock` has no scope; it always classifies General/FO positions
  (`backend/app/services/metricas.py:19-56,151-162`, `backend/app/api/v1/metricas.py:66-70`).
- Frontend: `useEstadoStock(puedeGeneralFo)` is called once and the same General/FO card is rendered on both tabs
  (`frontend/src/pages/Metricas.tsx:346,411-418`; `frontend/src/hooks/useMetricas.ts:20-26`).
- No per-Unidad stock-state aggregate exists in Métricas. `GET /equipos/{id}/inventario` classifies per material but
  hides stored zero balances (`backend/app/api/v1/equipos.py:202`, `stock_actual > 0`).

On `General / FO (30 días)` operators also lack a quick list of which materials are in alert.

## What changes
1. `Por Unidad (7 días)`: the General/FO card disappears; a stock-state donut scoped to the selected Unidad is shown.
   The first active Unidad stays auto-selected (current default) and the donut follows the dropdown.
   Classification uses the Unidad's own stock and its effective minimum (see D2), via `fn_estado_stock`.
2. `General / FO (30 días)`: the existing donut and summary stay; INSIDE the same `Estado de stock (General / FO)`
   card, beside them, a vertically scrollable list shows only CRITICO/BAJO positions (color square + description
   only), CRITICO before BAJO. No new card; `Valor por categoría (MXN)` keeps grid cell 2 on both tabs.
   Owner live-check amendment 2026-12-18: the same list also appears inside `Estado de stock (Unidad)` for the
   selected Unidad.
3. Backend: classification and alert list come from PostgreSQL (`fn_estado_stock`); the frontend only draws.
   One OpenAPI contract change (owner-gated, see spec §Contract gate).

## Out of scope (explicit)
- `Valor por categoría (MXN)`: its logic, endpoint/contract (`GET /metricas/valor-categoria`), its card component,
  props, markup, known right-edge clipping and its grid cell 2 position (both tabs) are NOT touched by this change.
- Login 429 lockout behaviour/bugs.
- `Cobertura de inventario (días)` card, `GET /metricas/cobertura`, the Unidad inventory route and any write path
  for minimums (`PATCH /equipos/{equipo_id}/inventario/{material_id}` already exists and is reused as-is).
- No DB migration, no new permission, no change to `fn_estado_stock`.

## Impact
- Backend: `app/schemas/metricas.py`, `app/services/metricas.py`, `app/api/v1/metricas.py`, tests.
- Contract: new frozen artifact set + test; `hashrelation/s06/t01/*` and `hashrelation/s01/t25/*` stay byte-identical.
- Frontend: `src/schemas/metricas.ts`, `src/services/metricas.ts`, `src/hooks/useMetricas.ts`,
  `src/hooks/queryKeys.ts`, `src/pages/Metricas.tsx`, tests.
- Deploy: no schema change; backend and SPA bundle must be promoted together (strict Zod, see plan §Deploy).

## Decisions
Locked by the owner 2026-12-18; see `spec.md` §Decisions. Contract artifacts: `hashrelation/mud/t03/`.
