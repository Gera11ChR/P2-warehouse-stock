# Plan — metrics-unit-stock-donut

Order: Backend-First (service/SQL → API → contract gate → frontend). Decisions LOCKED 2026-12-18: D1-A, D2-A, D3-A, D4-A, D5, D6-B, D7-A (`spec.md`).

## API contract (D1-A)
Request: `GET /api/v1/metricas/estado-stock?scope=general_fo|unidad&equipo_id=<int>0>`
(`scope` default `general_fo`; `equipo_id` required iff `unidad`; params, 422s and authorization identical to `/cobertura`).

Response `EstadoStockOut` (`extra="forbid"`, exact-JSON via `_json_exacto`):
```json
{
  "scope": "unidad",
  "generated_at": "2026-12-18T10:00:00-06:00",
  "equipo_id": 7,
  "total": 12,
  "sin_minimo": 3,
  "estados": [
    {"estado": "CRITICO", "cantidad": 2, "porcentaje": 16.7},
    {"estado": "BAJO",    "cantidad": 1, "porcentaje": 8.3},
    {"estado": "OPTIMO",  "cantidad": 9, "porcentaje": 75.0}
  ],
  "alertas": [
    {"estado": "CRITICO", "origen": "UNIDAD", "almacen_id": null, "material_id": 42, "descripcion": "Cable drop 2 hilos"},
    {"estado": "CRITICO", "origen": "UNIDAD", "almacen_id": null, "material_id": 17, "descripcion": "Conector SC/APC"},
    {"estado": "BAJO",    "origen": "UNIDAD", "almacen_id": null, "material_id": 8,  "descripcion": "Roseta óptica"}
  ]
}
```
`general_fo`: `equipo_id: null`, `origen` ∈ `GENERAL|FO`, `almacen_id` set for GENERAL, null for FO.
New schema `EstadoStockAlertaOut {estado: CRITICO|BAJO, origen: GENERAL|FO|UNIDAD, almacen_id: int|null,
material_id: int, descripcion: str}`. `EstadoStockOut.scope` becomes `ScopeMetricas`.

## Backend (owner: codex)
- `app/services/metricas.py`: replace `_ESTADO_STOCK` with a template over `{posiciones}` (like `_COBERTURA`):
  CTE `clasificadas` = positions ⨝ active catalog (+ `LEFT JOIN equipo_material_config emc ON emc.equipo_id =
  :equipo_id AND emc.material_id = p.material_id` for unidad) with
  `fn_estado_stock(stock_actual, <minimo>)`; `<minimo>` = `c.stock_minimo` (general_fo) or
  `coalesce(emc.stock_minimo_local, c.stock_minimo)` (unidad, D2-A). Counts/percentages SQL unchanged.
  Second statement (same transaction/snapshot) or a UNION branch returns `alertas` ordered per D4.
  `_POSICIONES_UNIDAD` reused (includes stored zeros, D3-A). `estado_stock(session, scope, equipo_id)`.
  Run both queries in one `REPEATABLE READ`-equivalent snapshot or a single statement so counts == alertas (AC-003.1);
  preferred: single statement with `json_agg` or two result sets from one CTE via `UNION ALL` + discriminator column.
- `app/schemas/metricas.py`: `EstadoStockAlertaOut`; `EstadoStockOut.scope: ScopeMetricas`, `equipo_id: int | None`,
  `alertas: list[EstadoStockAlertaOut]`.
- `app/api/v1/metricas.py:66-70`: add `scope: ScopeMetricas = "general_fo", equipo_id: EquipoQuery = None`; call
  `_autorizar_scope(session, actor, scope, equipo_id)`; docstring.
- Tests `tests/test_s06_metricas.py` (extend) or new `tests/test_metricas_estado_unidad.py`: AC-001.x, 002.x, 003.x,
  tenant isolation (reuse `test_metricas_aislamiento_tenants` fixtures), read-only check.
- Contract: per `spec.md` §Contract gate (new `hashrelation/mud/t03/` set + `tests/test_openapi_contract_mud.py`,
  edit `tests/test_openapi_contract_s06.py`). Generated with `backend/scripts/export_openapi.py`.

## Frontend (owner: claude)
- `src/schemas/metricas.ts`: `estadoStockAlertaSchema` (strict); `estadoStockSchema` gets `scope: metricasScope`,
  `equipo_id: z.number().int().nullable()`, `alertas: z.array(...)`.
- `src/services/metricas.ts`: `getEstadoStock(scope, equipoId)` using `paramsScope` (as siblings).
- `src/hooks/queryKeys.ts` + `src/hooks/useMetricas.ts`: `useEstadoStock(scope, equipoId, enabled)` keyed by
  `(scope, unidad)` with `unidadDeScope`; enabled when `general_fo && puedeGeneralFo` or `unidad && equipoId`.
- `src/pages/Metricas.tsx`:
  - `const estadoStock = useEstadoStock(scope, equipoId, scope === 'general_fo' ? puedeGeneralFo : true)`.
  - Default Unidad: unchanged logic (`equipoId = selected ?? activos[0]`), so first active Unidad loads at once.
  - Card titles: `Estado de stock (General / FO)` on `general_fo`, `Estado de stock (Unidad)` on `unidad`; both read
    the same `estadoStock` query (one request per tab/Unidad).
  - `EstadoStockContenido({ data, mostrarAlertas })`: the existing donut + legend + `Posiciones clasificadas` block and
    the SIN_MINIMO note are kept as-is. Only when `mostrarAlertas` (`scope === 'general_fo'`) the summary block and a new
    `AlertasStock` list are wrapped side by side [D6-B]:
    ```
    <div className="flex flex-wrap gap-4">            // stacks underneath when it does not fit
      <div className="shrink-0 ...">{donut + legend (unchanged markup)}</div>
      <AlertasStock alertas={data.alertas} />        // min-w-0 flex-1 basis-56
    </div>
    ```
    On `unidad` the alert list is never rendered (`mostrarAlertas=false`).
  - `AlertasStock`: empty → `<p className="text-sm text-slate-500">Sin materiales en alerta</p>`; otherwise
    `<ul aria-label="Materiales en alerta" className="max-h-[22rem] overflow-y-auto pr-1 space-y-1 min-w-0">`, each
    `<li data-testid="alerta-fila" key={`${origen}-${almacen_id ?? ''}-${material_id}`} className="flex items-start gap-2">`
    = `<Muestra color={ESTADOS[estado].color} />` (`#EF4444` CRITICO / `#F59E0B` BAJO) +
    `<span className="sr-only">{ESTADOS[estado].etiqueta}</span>` (`Crítico`/`Bajo`) +
    `<span className="min-w-0 text-sm text-slate-800 wrap-anywhere">{descripcion}</span>`.
    Nothing else per row: no SKU, stock/minimum, section/origin tag, percentage or MXN.
  - Grid (`xl:grid-cols-2`) order is UNCHANGED on both tabs: cell 1 = Estado de stock card (General / FO or Unidad),
    cell 2 = `Valor por categoría (MXN)`, then Cobertura (span 2). Valor's `<Tarjeta>` JSX, position,
    `ValorCategoriaContenido`, props and clipping are not edited.
  - On `Por Unidad` the old `puedeGeneralFo &&` gate becomes `listo &&` for the Unidad card; on `general_fo` it stays
    `puedeGeneralFo` (scope is only `general_fo` when `puedeGeneralFo`).
- Tests `src/pages/__tests__/Metricas.test.tsx`, `src/services/__tests__/metricas.test.ts`, schema test:
  MUD-004/005/006 ACs: tab switching, Unidad switching refetch, no General/FO card and no alert list on the Unidad
  tab, alert list inside the General/FO card, rows = square + sr-only label + description only, order preserved,
  `max-h-[22rem] overflow-y-auto`, exact `Sin materiales en alerta`, Valor in grid cell 2 on both tabs, error states.

## Deploy / rollback
- No migration, no new permission, no data change; `fn_estado_stock` and `equipo_material_config` already exist.
- Strict Zod: backend and SPA bundle must be promoted together. Build/verification (T07) runs only in
  `/home/gerar/P2-Implementations/frontend`; `/home/gerar/P2/frontend/dist`, `~/p2-local/` and the `start_lan.py`
  `:8443` service are rebuilt/tested only in Phase 4 (T08) after explicit owner approval. A stale open tab shows the
  card error until reload; no data risk.
- Rollback = revert the commit(s); no schema to roll back.
