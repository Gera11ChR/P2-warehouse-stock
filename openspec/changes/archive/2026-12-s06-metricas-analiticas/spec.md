# Specification — S06: Real Analytical Metrics Dashboard

**Change ID:** `2026-12-s06-metricas-analiticas` · **Status:** DRAFT — awaiting Checkpoint AB · **Revision:** v1.0 (2026-12-15)
**Canonical source:** this file is canonical. `ears.md` is derived from it; `plan.md` holds mechanisms; `proposal.md` holds the current-state evidence.
**Convention:** `REQ-<DOMAIN>-<NNN>`, scenarios `AC-<DOMAIN>-<NNN>.<k>`. Domains: `STK` (Metric A, stock health), `COB` (Metric B, coverage), `VAL` (Metric C, value by category), `SEC` (authorization/tenant), `API` (contract), `UI` (frontend), `OPS` (baseline/regression). `[Qn]` = owner decision (§3.1); `[Dn]` = planner-derived decision (§3.2), ratified by the Checkpoint AB approval.

## 1. Scope (`docs/Seasons.md` S06.1)
1. **Metric A, Estado de stock:** a three-state donut (Óptimo / Bajo / Crítico) over General + FO positions only, with the S02 thresholds, counts, percentages and a coherent denominator. Unit stock is excluded.
2. **Metric B, Días de cobertura:** `existencia actual / consumo promedio diario` per material and inventory context. General/FO uses a 30-day window ÷ 30; each Unit uses its own 7-day window ÷ 7, never blended. Horizontal bars show the result, and an explicit **Sin consumo registrado** state replaces any division by zero.
3. **Metric C, Valor del Inventario por Categoría:** a monetary donut, `Σ(stock_actual × valor_unitario)` in MXN, over an explicit population, with no double counting and no cross-tenant leakage.

## 2. Exclusions (S06.2 + owner guardrail)
- No hard-coded or demo figures.
- No forecasting, purchase recommendations, automatic replenishment or ML.
- No change to inventory transactions to fabricate events.
- No Unit stock in the stock-health donut.
- No migration, DB view, index, cache table, materialized view or background job.
- No export, no new dependency or chart library, no extra filter, no coverage colour thresholds, no Design §5.2 top KPI row.

## 3. Decisions

### 3.1 Owner decisions (D-176, 2026-12-15)
| # | Decision |
|---|---|
| Q1 | Read-only SQL aggregation in a new `app/services/metricas.py`. Zero migrations (head `0033`), no new DB views, no indexes unless proven necessary. |
| Q2 | Metric A: one row per inventory position (General = `inventario_almacen` with `secciones.tipo='GENERAL'`; FO = `inventario_fibra`), classified by `fn_estado_stock(stock_actual, catalogo_materiales.stock_minimo)`. `SIN_MINIMO` is excluded from the numerator and the denominator and reported separately as `sin_minimo`. |
| Q3 | Metric B event inclusion matrix (§4.2). |
| Q4 | Rolling window ending *now* in `P2_REPORTES_TZ` (`America/Mexico_City`): General/FO `[now−30 d, now)` ÷ 30; each Unit `[now−7 d, now)` ÷ 7. Fixed denominators, no prorating. |
| Q5 | Outflow total `0` → `sin_consumo_registrado: true` and no days value. Outflow `> 0` with stock `0` → `0` days. No separate minimum-history threshold. |
| Q6 | Metric C: `Σ(stock_actual × valor_unitario)` in `Decimal`, MXN. Default scope `general_fo` plus a per-Unit selector. A material held in General and FO is valued once on its summed stock. `categoria_id IS NULL` → "Sin categoría". Soft-deleted materials still holding stock are **included**. Display is rounded to 2 dp MXN; percentages come from unrounded totals; the rounding is documented (§4.4). |
| Q7 | The stored `valor_unitario` (including the `1.000` default) is authoritative. No price history and no missing-price flag. The DB `CHECK` forbids negative prices, so there is no invalid-price branch. |
| Q8 | New permission `metricas.ver`: fixed for `OA`, initial + ceiling for `SZ`/`TC`, absent for `PA` (403). The server enforces the scope matrix (§4.5). |
| Q9 | Read-only `GET /api/v1/metricas/estado-stock`, `/cobertura`, `/valor-categoria`, with deterministic ordering and the metadata of §4.6. A new contract snapshot `hashrelation/s06/` is created, behind an owner gate. |
| Q10 | A new Option C-style `Métricas` page (page key `metricas`, gated by `metricas.ver`) with the selector "General / FO (30 días)" / "Por Unidad (7 días)". Bars show the raw days value or "Sin consumo registrado". No invented thresholds. Sección General KPIs are untouched. Existing libraries only. |
| Q11 | Computed on request; only the TanStack Query client cache. |
| Q12 | Multi-agent matrix as in S05 (`tasks.md` §0). `docs/Seasons.md` §S06.6 is amended status-only at Checkpoint AB. The S05 residuals are independent. |

### 3.2 Planner-derived decisions (code-grounded; ratified with Checkpoint AB)
| # | Decision | Reason |
|---|---|---|
| D1 | The confirmation instant of a `TEAMS` movement is `min(auditoria_eventos.created_at)` over its `TEAMS_TRANSFERENCIA` events (`detalles->>'movimiento_id'`). | `movimientos_cabecera` stores no confirmation time (`updated_at` is not set by `fn_procesar_movimiento`). S02 notifications use the same rule. |
| D2 | General positions are restricted to **active** `GENERAL` sections. Metrics A and B count **active** materials only; Metric C includes soft-deleted materials (Q6). | Matches the inventory screens and `fn_valor_total_inventario`; Q6 overrides for value only. |
| D3 | `general_fo` data requires **both** `inv_general.ver` and `inv_fo.ver`; `unidad` data requires `unidad_inv.ver` plus assignment (OA: any Unit). | A partial General-only or FO-only population would silently change the denominator. Fail-closed. |
| D4 | Metric C groups by the catalog `categoria_id`, also in Unit scope; a Unit's local category override is ignored. | Q6 names `catalogo_materiales.categoria_id`. |
| D5 | Scope is passed as a query parameter (`scope=general_fo` or `scope=unidad&equipo_id=N`); there is no `/unidades/{id}` sub-route. | Q9 allows either form; one form keeps 3 operations (guardrail). |
| D6 | Navigation: "Métricas" is the first sidebar item (Structure §3). `metricas` is appended to `ORDEN_PAGINAS` after `auditoria`, so no role's landing page changes. | Visible placement per design, without behaviour drift. |

## 4. Data definitions

### 4.1 Populations
| Metric / scope | Rows (one per position) | Filters |
|---|---|---|
| A (`general_fo` only) | `inventario_almacen` ⋈ `secciones` (`tipo='GENERAL'`, `is_active`) ∪ `inventario_fibra` | `catalogo_materiales.is_active` [D2] |
| B `general_fo` | same positions as A, including `SIN_MINIMO` rows | same as A |
| B `unidad` | `inventario_equipos` where `equipo_id = N` | `catalogo_materiales.is_active` [D2] |
| C `general_fo` | per material: Σ stock of the A positions (General sections + FO) | soft-deleted materials **included** [Q6]; only categories with `valor > 0` are listed |
| C `unidad` | per material: `inventario_equipos.stock_actual` of Unit `N` | as above |

Within one material and context, stock and outflow are the same `NUMERIC(12,3)` quantity of that material, so the unit of measure matches by construction.

### 4.2 Metric B event inclusion / exclusion matrix [Q3]
| Event | General/FO (30 d) | Unit N (7 d) |
|---|---|---|
| `TEAMS` line, header `CONFIRMADO`, effective origin = the position (`COALESCE(md.origen_almacen_id, c.origen_almacen_id)`; an `FO` section origin = the FO position), confirmed [D1] in window | **Included** (`movimientos_detalle.cantidad`) | Excluded (incoming to the Unit) |
| `TEAMS` `BORRADOR` | Excluded | Excluded |
| `TEAMS` confirmed then `CANCELADO` | Excluded | Excluded |
| `DEVOL` (Unit → General/FO) | Excluded (inflow) | Excluded (Unit outgoing return) |
| Stock adjustments (`fn_ajustar_stock_*`, initial loads, FO edits/deletes) | Excluded | n/a |
| Closure item: `seguimientos.estado='CERRADA'`, `equipo_id = N`, `closed_at` in window | n/a | **Included** (`seguimiento_items.cantidad_consumida`) |
| Closure item of another Unit | n/a | Excluded (no blending) |
| `ABIERTA` item (`cantidad_consumida IS NULL`) | n/a | Excluded |
| Event outside the window | Excluded | Excluded |

Closures have no cancellation state (`ABIERTA`/`CERRADA` only), so there is nothing to reverse.

### 4.3 Formulas and windows [Q4, Q5]
- `hasta = now()`; `desde = ((now() AT TIME ZONE tz) − N days) AT TIME ZONE tz`, with `tz = P2_REPORTES_TZ` and `N ∈ {30, 7}`. An event counts when `desde <= instant < hasta`.
- `salidas_ventana = Σ included quantities`; `consumo_promedio_diario = salidas_ventana / N`.
- `salidas_ventana = 0` → `sin_consumo_registrado = true`, `dias_cobertura = null`.
- Otherwise `dias_cobertura = stock_actual / consumo_promedio_diario`; stock `0` gives `0`.
- Thresholds: `fn_estado_stock` unchanged. With `minimo = 0`, stock `0` is `CRITICO` and any stock above `0` is `OPTIMO`.

### 4.4 Rounding (computed in PostgreSQL `NUMERIC`; Python and React only format)
| Value | Returned by the API | Displayed |
|---|---|---|
| `stock_actual`, `salidas_ventana`, `valor`, `total` (C) | exact `NUMERIC` (no rounding) | MXN: `es-MX`, exactly 2 dp; quantities as returned |
| `consumo_promedio_diario` | half-up 3 dp, from exact values | as returned |
| `dias_cobertura` | half-up 1 dp, from exact values | as returned + " d" |
| `porcentaje` (A, C) | half-up 1 dp, from exact counts/values; `null` when the denominator is `0` | as returned + " %" |

- **Reconciliation:** in the API, `Σ categorias[].valor = total` exactly.
- **Display:** each slice and the total are rounded independently to 2 dp, so the displayed slices can differ from the displayed total by at most `0.005 × (number of slices)`. Percentages can sum to 100 ± `0.05 × (number of slices)`. The page shows the rounding note.

### 4.5 Scope and permission matrix [Q8, D3]
| Request | Route gate | Handler check | OA | SZ / TC (initial) | SZ / TC + grants `inv_general.ver` & `inv_fo.ver` | PA |
|---|---|---|---|---|---|---|
| `estado-stock`; `cobertura` / `valor-categoria` with `scope=general_fo` | `metricas.ver` | holds `inv_general.ver` **and** `inv_fo.ver` | 200 | 403 | 200 | 403 |
| `cobertura` / `valor-categoria` with `scope=unidad&equipo_id=N` | `metricas.ver` | holds `unidad_inv.ver`; OA any Unit, else an `equipos_integrantes` row for the account | 200; unknown or inactive `N` → 404 | 200 if assigned; else 403 (incl. unknown `N`) | same | 403 |

- The tenant comes only from `principal.organization_id`; no request field selects an organization.
- `metricas.ver` is never MFA step-up gated (read-only).

### 4.6 Response metadata [Q9]
- **All:** `scope`, `generated_at` (= `hasta`, ISO-8601 with offset).
- **`cobertura`:** `equipo_id` (`null` for `general_fo`), `window_days`, `total` (row count), `sin_consumo_registrado` (count of flagged rows), `items[]`.
- **`items[]`:** `origen` (`GENERAL`/`FO`/`UNIDAD`), `almacen_id` (`GENERAL` only, else `null`), `material_id`, `codigo`, `descripcion`, `u_m`, `stock_actual`, `salidas_ventana`, `consumo_promedio_diario`, `dias_cobertura`, `sin_consumo_registrado`.
- **`estado-stock`:** `total` (classified rows), `sin_minimo`, `estados[]` = exactly `CRITICO`, `BAJO`, `OPTIMO` in that order, each `{estado, cantidad, porcentaje}`.
- **`valor-categoria`:** `equipo_id`, `moneda` = `"MXN"`, `total`, `categorias[]` = `{categoria_id, categoria, valor, porcentaje}`.
- **Ordering:**
  - `items`: computed rows first, by `dias_cobertura` ascending, then the `sin_consumo_registrado` rows; ties by `origen`, `almacen_id`, `material_id`.
  - `categorias`: by `valor` descending, then `categoria_id` ascending (nulls last).

## 5. Requirements

### 5.1 STK — Metric A, stock health

### Requirement: REQ-STK-001 Population and classification
THE SYSTEM SHALL classify every General and FO position of §4.1 with `fn_estado_stock(stock_actual, catalogo_materiales.stock_minimo)` and SHALL NOT include Unit positions `[Q2, D2]`.

#### Scenario: AC-STK-001.1 Fixture counts
- **WHEN** `estado-stock` is requested for the stock fixture
  - General: `5/10`, `10/10`, `0/0`, `12/10`, `13/10`, `50/NULL` (stock/min)
  - FO: `2/4`, `5/4`, `100/4`
  - extra rows: a Unit position `0/10`, a soft-deleted material `1/10` in General, and a position `1/10` in an inactive `GENERAL` section
- **THEN** the response reports `CRITICO` 4, `BAJO` 2, `OPTIMO` 2, `total` 8, `sin_minimo` 1, and the extra rows are not counted

### Requirement: REQ-STK-002 Denominator and percentages
THE SYSTEM SHALL compute each state's `porcentaje` as `cantidad / total × 100` (half-up 1 dp), where `total` excludes `SIN_MINIMO` rows that are reported only as `sin_minimo`, and SHALL return `porcentaje = null` when `total = 0` `[Q2]`.

#### Scenario: AC-STK-002.1 Percentages
- **WHEN** the AC-STK-001.1 fixture is requested
- **THEN** the percentages are `50.0`, `25.0`, `25.0`

#### Scenario: AC-STK-002.2 Empty population
- **WHEN** the tenant has no General/FO positions, or only `SIN_MINIMO` ones
- **THEN** `total` is `0`, every `cantidad` is `0`, every `porcentaje` is `null`, and the response is 200 with no error

### 5.2 COB — Metric B, coverage

### Requirement: REQ-COB-001 General/FO 30-day coverage
WHEN `cobertura` is requested with `scope=general_fo`, THE SYSTEM SHALL return one item per §4.1 position, with `salidas_ventana` built only from the events §4.2 includes for General/FO over the 30-day window of §4.3, `consumo_promedio_diario = salidas_ventana / 30`, and `dias_cobertura = stock_actual / consumo_promedio_diario` `[Q3, Q4, D1]`.

#### Scenario: AC-COB-001.1 Hand-calculated fixture
- **WHEN** an FO material (DROP) has stock `12000` and confirmed `TEAMS` lines of `3600` in the window, and a General material (Módem) has stock `90` and `180`
- **THEN** DROP returns `consumo_promedio_diario` `120.000` and `dias_cobertura` `100.0`; Módem returns `6.000` and `15.0`

#### Scenario: AC-COB-001.2 Exclusions
- **WHEN** the same materials also carry each of these:
  - a `BORRADOR` `TEAMS`;
  - a `TEAMS` confirmed then cancelled;
  - a `DEVOL` into General;
  - a negative stock adjustment;
  - a `TEAMS` from another General section;
  - a `TEAMS` confirmed 31 days ago
- **THEN** the values of AC-COB-001.1 are unchanged

### Requirement: REQ-COB-002 Per-Unit 7-day coverage
WHEN `cobertura` is requested with `scope=unidad&equipo_id=N`, THE SYSTEM SHALL return one item per position of Unit `N`, with `salidas_ventana` built only from `cantidad_consumida` of Unit `N`'s `CERRADA` closures whose `closed_at` falls in the 7-day window of §4.3, and `consumo_promedio_diario = salidas_ventana / 7` `[Q3, Q4]`.

#### Scenario: AC-COB-002.1 Hand-calculated, not blended
- **WHEN** Unit A holds stock `14` of material X and closed `21` of it in the window, while Unit B closed `70` of X
- **THEN** Unit A returns `consumo_promedio_diario` `3.000` and `dias_cobertura` `4.7`, independent of Unit B

#### Scenario: AC-COB-002.2 Exclusions
- **WHEN** Unit A also has:
  - an `ABIERTA` consumption of X;
  - a closure of X with `closed_at` 8 days ago;
  - an incoming confirmed `TEAMS` of X;
  - a confirmed `DEVOL` of X
- **THEN** the values of AC-COB-002.1 are unchanged

### Requirement: REQ-COB-003 No fabricated coverage
IF `salidas_ventana` of an item is `0`, THEN THE SYSTEM SHALL return `sin_consumo_registrado = true` and `dias_cobertura = null`, never a finite, infinite or division-error value; and WHEN `salidas_ventana > 0` and `stock_actual = 0`, THE SYSTEM SHALL return `dias_cobertura = 0` `[Q5]`.

#### Scenario: AC-COB-003.1 Zero demand
- **WHEN** a position with stock `50` has no included event in the window, in either scope
- **THEN** its item has `sin_consumo_registrado: true`, `dias_cobertura: null`, `consumo_promedio_diario: 0`, the response is 200, and the top-level `sin_consumo_registrado` count includes it

#### Scenario: AC-COB-003.2 Stock exhausted
- **WHEN** a position with stock `0` has included outflow `30` in the 30-day window
- **THEN** its item has `dias_cobertura: 0.0` and `sin_consumo_registrado: false`

### 5.3 VAL — Metric C, value by category

### Requirement: REQ-VAL-001 General/FO valuation
WHEN `valor-categoria` is requested with `scope=general_fo`, THE SYSTEM SHALL sum, per material, the stock of all its General and FO positions once, multiply by `valor_unitario`, group by catalog category (`null` → "Sin categoría"), include soft-deleted materials that still hold stock, and exclude Unit stock `[Q6, Q7, D4]`.

#### Scenario: AC-VAL-001.1 Hand-calculated fixture
- **WHEN** the value fixture holds these materials:
  - M1 "Fibra Óptica": General `10` + FO `5` at `100.000`;
  - M2 "Conectividad": General `3` at `33.333`;
  - M3 with no category: FO `2` at the default `1.000`;
  - M4 soft-deleted, "Conectividad": General `1` at `50.000`;
  - additionally, a Unit holding `50` of M1
- **THEN** the categories are:
  - "Fibra Óptica" `1500.000` (`90.8` %);
  - "Conectividad" `149.999` (`9.1` %);
  - "Sin categoría" `2.000` (`0.1` %);
  - `total` `1651.999`, `moneda` `"MXN"`

### Requirement: REQ-VAL-002 Per-Unit valuation
WHEN `valor-categoria` is requested with `scope=unidad&equipo_id=N`, THE SYSTEM SHALL value only Unit `N`'s positions by the same rule `[Q6, D4]`.

#### Scenario: AC-VAL-002.1 One Unit only
- **WHEN** Unit A holds `50` of M1 and Unit B holds `7` of M2 (AC-VAL-001.1 prices)
- **THEN** Unit A returns only "Fibra Óptica" `5000.000` (`100.0` %), `total` `5000.000`, and nothing from General, FO or Unit B

### Requirement: REQ-VAL-003 Reconciliation and documented rounding
THE SYSTEM SHALL return exact `NUMERIC` values such that `Σ categorias[].valor = total`, compute percentages from the exact values, and display MXN values rounded to 2 dp with the rounding note of §4.4 `[Q6]`.

#### Scenario: AC-VAL-003.1 Exact identity
- **WHEN** any `valor-categoria` response of the backend suite is checked
- **THEN** `Σ valor == total` holds as an exact `Decimal` equality

#### Scenario: AC-VAL-003.2 Displayed reconciliation
- **WHEN** the page renders the AC-VAL-001.1 response
- **THEN** it shows `1,500.00`, `150.00`, `2.00` and a total of `1,652.00` MXN, with the rounding note

### 5.4 SEC — authorization and tenant

### Requirement: REQ-SEC-001 Permission `metricas.ver`
THE SYSTEM SHALL gate the three `metricas` routes with `metricas.ver`, granted fixed to `OA`, initial and within the ceiling for `SZ` and `TC`, and never to `PA` `[Q8]`.

#### Scenario: AC-SEC-001.1 Role matrix
- **WHEN** the permission and route matrices are evaluated
- **THEN** `metricas.ver` is in the OA fixed set, the SZ/TC initial and ceiling sets, and not in the PA set; the three routes are in `ROUTE_PERMISSIONS` with exactly `{metricas.ver}`; and a PA session receives 403 on each

### Requirement: REQ-SEC-002 Server-side scope
IF the session does not satisfy the handler check of §4.5 for the requested scope, THEN THE SYSTEM SHALL answer 403 (or 404 for an OA request on an unknown or inactive Unit) and return no metric data `[Q8, D3]`.

#### Scenario: AC-SEC-002.1 General/FO scope
- **WHEN** an SZ or TC session with default permissions requests `estado-stock` or `scope=general_fo`
- **THEN** it receives 403; after `inv_general.ver` and `inv_fo.ver` are granted, the same request returns 200; with only one of the two it still receives 403

#### Scenario: AC-SEC-002.2 Unit scope
- **WHEN** an SZ/TC session requests `scope=unidad` for an assigned Unit, an unassigned Unit and a non-existent id, and an OA session requests a non-existent and an inactive id
- **THEN** SZ/TC receive 200, 403 and 403; OA receives 404 and 404; no 403/404 body contains metric values

### Requirement: REQ-SEC-003 Tenant isolation
THE SYSTEM SHALL compute every metric only from the operational DB of the session's tenant, resolved from `principal.organization_id`.

#### Scenario: AC-SEC-003.1 Two tenants
- **WHEN** tenants A and B hold distinguishable fixtures and an OA of tenant B requests all three metrics, including `scope=unidad` with a tenant-A Unit id
- **THEN** no response contains tenant A's materials, counts or values, and the tenant-A Unit id resolves only within tenant B (404 if absent)

### 5.5 API — contract

### Requirement: REQ-API-001 Shape, validation and determinism
THE SYSTEM SHALL expose exactly the three `GET` operations of §4.6, reject an invalid `scope`, a missing `equipo_id` with `scope=unidad`, or an `equipo_id` with `scope=general_fo` with 422, and return identical bodies apart from `generated_at` for repeated requests on unchanged data `[Q9, D5]`.

#### Scenario: AC-API-001.1 Metadata and ordering
- **WHEN** each endpoint is called twice on the same fixture
- **THEN** every field of §4.6 is present, the ordering rules hold, and both bodies are equal after removing `generated_at`

#### Scenario: AC-API-001.2 Invalid parameters
- **WHEN** `scope=otro`, `scope=unidad` without `equipo_id`, or `scope=general_fo&equipo_id=1` is requested
- **THEN** the response is 422

### Requirement: REQ-API-002 Contract freeze
THE SYSTEM SHALL freeze the OpenAPI contract in `hashrelation/s06/t01/` after owner approval of a diff that contains only the three added operations and their schemas, and SHALL keep `hashrelation/s01..s03/` byte-identical `[Q9]`.

#### Scenario: AC-API-002.1 Approved diff
- **WHEN** the S06 contract suite runs
- **THEN** the live export equals the frozen S06 snapshot, the S03 → S06 diff lists only `+3` operations and their schemas, and the s01/s02/s03 artifact hashes are unchanged

### 5.6 UI — frontend

### Requirement: REQ-UI-001 Navigation entry
WHEN the session holds `metricas.ver`, THE SYSTEM SHALL show "Métricas" as the first sidebar entry and render the Métricas page with breadcrumb `Métricas`; IF the session lacks it, THEN THE SYSTEM SHALL hide the entry and ignore navigation to page `metricas` `[Q10, D6]`.

#### Scenario: AC-UI-001.1 Visibility and landing
- **WHEN** OA, SZ, TC and PA sessions render the shell and call `navegar({ page: 'metricas' })`
- **THEN**:
  - OA/SZ/TC see "Métricas" first and reach the page;
  - PA sees no entry and its route does not change;
  - every role's landing page (`primeraPaginaVisible`) is unchanged

### Requirement: REQ-UI-002 Charts from real data
THE SYSTEM SHALL render the three cards only from the `metricas` API responses:
- a three-colour donut (`#EF4444` Crítico, `#F59E0B` Bajo, `#10B981` Óptimo) with a count + percentage legend and the `sin_minimo` note;
- single-colour horizontal bars showing the returned `dias_cobertura` or "Sin consumo registrado";
- a monetary donut with MXN values and percentages.

A selector "General / FO (30 días)" / "Por Unidad (7 días)" with a Unit select SHALL drive the coverage and value cards `[Q10, Q11]`.

#### Scenario: AC-UI-002.1 Rendering and selector
- **WHEN** the page renders with mocked services returning the AC-STK/COB/VAL fixtures, and the user switches to "Por Unidad (7 días)" and picks a Unit
- **THEN** the legends, bar labels and MXN values equal the fixture values, the services are called with `scope=unidad&equipo_id=<id>`, and no other numeric literal reaches the DOM

#### Scenario: AC-UI-002.2 States
- **WHEN** a request is pending, fails, returns empty data, returns `sin_consumo_registrado` items, the session lacks the General/FO read permissions, or has no assigned Unit
- **THEN** the page shows, in order:
  - a loading state;
  - an error message;
  - "Sin datos";
  - "Sin consumo registrado" with no bar length;
  - no General/FO option or Estado de stock card, defaulting to "Por Unidad (7 días)";
  - "Sin Unidades asignadas"

### Requirement: REQ-UI-003 Existing UI and dependencies untouched
THE SYSTEM SHALL keep the Sección General KPIs and other pages unchanged and SHALL add no frontend or backend dependency `[Q10]`.

#### Scenario: AC-UI-003.1 No collateral change
- **WHEN** the S06 diff is inspected
- **THEN** the `KpiCards`/`SeccionGeneral` code and tests are unedited and green, and `package.json`, `pnpm-lock.yaml`, `pyproject.toml` and `uv.lock` are unchanged

### 5.7 OPS — baseline and regression

### Requirement: REQ-OPS-001 No schema change
THE SYSTEM SHALL introduce no migration, view, index, trigger or function: Alembic head stays `0033` `[Q1]`.

#### Scenario: AC-OPS-001.1 Frozen schema
- **WHEN** the S06 diff is compared with `5c7b297`
- **THEN** `backend/alembic/` and `backend/alembic_control/` are unchanged, no `0034` exists, and `EXPECTED_TENANT_REVISION == "0033"`

### Requirement: REQ-OPS-002 Read-only metrics
WHEN any `metricas` endpoint is called, THE SYSTEM SHALL write nothing: no stock, ledger, audit, idempotency or notification row changes `[Q1, Q11]`.

#### Scenario: AC-OPS-002.1 No writes
- **WHEN** all three endpoints are called in every scope
- **THEN** the row counts and checksums of the inventory, movement, closure, folio, audit and notification tables are identical before and after

### Requirement: REQ-OPS-003 Performance and regression
THE SYSTEM SHALL answer each `metricas` endpoint within 3 s on the volume fixture of `plan.md` §6, without new indexes, and SHALL keep the full backend, SQL and frontend suites, mypy, lint and build green against the pre-season baseline `[Q1, Q11]`.

#### Scenario: AC-OPS-003.1 Volume probe
- **WHEN** the volume fixture is loaded on the private cluster and each endpoint and scope is called
- **THEN** each response is 200 within 3 s, and the timings are recorded

#### Scenario: AC-OPS-003.2 Full regression
- **WHEN** the full regression runs once before Checkpoint C
- **THEN** every suite passes, and the counts change only by the S06 test deltas

## 6. Acceptance evidence (`docs/Seasons.md` §S06.5)
| # | §S06.5 evidence | ACs | Automated check(s) |
|---|---|---|---|
| E1 | General+FO fixture yields exact red/yellow/green counts and percentages without Units | STK-001.1, STK-002.1, STK-002.2 | `test_s06_metricas.py` |
| E2 | 30-day General/FO and 7-day per-Unit coverage agree with hand-calculated fixtures under the approved inclusion policy | COB-001.1, COB-001.2, COB-002.1, COB-002.2 | `test_s06_metricas.py` |
| E3 | Zero demand never yields divide-by-zero, Infinity or fabricated coverage | COB-003.1, COB-003.2, UI-002.2 | `test_s06_metricas.py`; `Metricas.test.tsx` |
| E4 | Value by category = Σ valid `stock × price`; displayed slices sum to the displayed aggregate under documented rounding | VAL-001.1, VAL-002.1, VAL-003.1, VAL-003.2 | `test_s06_metricas.py`; `Metricas.test.tsx` |
| E5 | User/tenant restrictions prevent unauthorized metrics across organizations or Units | SEC-001.1, SEC-002.1, SEC-002.2, SEC-003.1, UI-001.1 | `test_s06_metricas.py`, `test_permissions_matrix.py`, `test_rbac_matriz.py`; `navAccess.test.ts`, `MainLayout.test.tsx` |
| E6 | Performance, build and prior operational regression acceptable | OPS-001.1, OPS-002.1, OPS-003.1, OPS-003.2, API-001.1, API-001.2, API-002.1, UI-003.1 | `test_s06_metricas.py` (volume probe, read-only, API); `test_openapi_contract_s06.py`; full regression (T03) |
| E7 | Ready-for-approval: real data in the UI, no demo numbers, owner sign-off | UI-002.1, UI-002.2 | `Metricas.test.tsx`; T03 grep for demo literals (`plan.md` §7); owner Checkpoint C |
