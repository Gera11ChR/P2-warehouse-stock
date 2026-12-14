# EARS Requirements — S06: Real Analytical Metrics Dashboard

**Change ID:** `2026-12-s06-metricas-analiticas` · **Derived from:** `spec.md` v1.0 (2026-12-15).
- Each sentence is copied word for word from the `### Requirement:` statement in `spec.md`, without the decision tags; lists are flattened to one line.
- If this file differs from `spec.md`, `spec.md` prevails and this file is regenerated, never edited by hand.

**Totals:** 19 requirements and 28 scenarios: STK 2/3, COB 3/6, VAL 3/4, SEC 3/4, API 2/3, UI 3/4, OPS 3/4. Patterns: ubiquitous 11, event-driven 5, unwanted behavior 1, complex 2.

## STK — Metric A, stock health
| REQ | Pattern | EARS |
|---|---|---|
| REQ-STK-001 | ubiquitous | THE SYSTEM SHALL classify every General and FO position of §4.1 with `fn_estado_stock(stock_actual, catalogo_materiales.stock_minimo)` and SHALL NOT include Unit positions. |
| REQ-STK-002 | ubiquitous | THE SYSTEM SHALL compute each state's `porcentaje` as `cantidad / total × 100` (half-up 1 dp), where `total` excludes `SIN_MINIMO` rows that are reported only as `sin_minimo`, and SHALL return `porcentaje = null` when `total = 0`. |

## COB — Metric B, coverage
| REQ | Pattern | EARS |
|---|---|---|
| REQ-COB-001 | event-driven | WHEN `cobertura` is requested with `scope=general_fo`, THE SYSTEM SHALL return one item per §4.1 position, with `salidas_ventana` built only from the events §4.2 includes for General/FO over the 30-day window of §4.3, `consumo_promedio_diario = salidas_ventana / 30`, and `dias_cobertura = stock_actual / consumo_promedio_diario`. |
| REQ-COB-002 | event-driven | WHEN `cobertura` is requested with `scope=unidad&equipo_id=N`, THE SYSTEM SHALL return one item per position of Unit `N`, with `salidas_ventana` built only from `cantidad_consumida` of Unit `N`'s `CERRADA` closures whose `closed_at` falls in the 7-day window of §4.3, and `consumo_promedio_diario = salidas_ventana / 7`. |
| REQ-COB-003 | complex | IF `salidas_ventana` of an item is `0`, THEN THE SYSTEM SHALL return `sin_consumo_registrado = true` and `dias_cobertura = null`, never a finite, infinite or division-error value; and WHEN `salidas_ventana > 0` and `stock_actual = 0`, THE SYSTEM SHALL return `dias_cobertura = 0`. |

## VAL — Metric C, value by category
| REQ | Pattern | EARS |
|---|---|---|
| REQ-VAL-001 | event-driven | WHEN `valor-categoria` is requested with `scope=general_fo`, THE SYSTEM SHALL sum, per material, the stock of all its General and FO positions once, multiply by `valor_unitario`, group by catalog category (`null` → "Sin categoría"), include soft-deleted materials that still hold stock, and exclude Unit stock. |
| REQ-VAL-002 | event-driven | WHEN `valor-categoria` is requested with `scope=unidad&equipo_id=N`, THE SYSTEM SHALL value only Unit `N`'s positions by the same rule. |
| REQ-VAL-003 | ubiquitous | THE SYSTEM SHALL return exact `NUMERIC` values such that `Σ categorias[].valor = total`, compute percentages from the exact values, and display MXN values rounded to 2 dp with the rounding note of §4.4. |

## SEC — authorization and tenant
| REQ | Pattern | EARS |
|---|---|---|
| REQ-SEC-001 | ubiquitous | THE SYSTEM SHALL gate the three `metricas` routes with `metricas.ver`, granted fixed to `OA`, initial and within the ceiling for `SZ` and `TC`, and never to `PA`. |
| REQ-SEC-002 | unwanted | IF the session does not satisfy the handler check of §4.5 for the requested scope, THEN THE SYSTEM SHALL answer 403 (or 404 for an OA request on an unknown or inactive Unit) and return no metric data. |
| REQ-SEC-003 | ubiquitous | THE SYSTEM SHALL compute every metric only from the operational DB of the session's tenant, resolved from `principal.organization_id`. |

## API — contract
| REQ | Pattern | EARS |
|---|---|---|
| REQ-API-001 | ubiquitous | THE SYSTEM SHALL expose exactly the three `GET` operations of §4.6, reject an invalid `scope`, a missing `equipo_id` with `scope=unidad`, or an `equipo_id` with `scope=general_fo` with 422, and return identical bodies apart from `generated_at` for repeated requests on unchanged data. |
| REQ-API-002 | ubiquitous | THE SYSTEM SHALL freeze the OpenAPI contract in `hashrelation/s06/t01/` after owner approval of a diff that contains only the three added operations and their schemas, and SHALL keep `hashrelation/s01..s03/` byte-identical. |

## UI — frontend
| REQ | Pattern | EARS |
|---|---|---|
| REQ-UI-001 | complex | WHEN the session holds `metricas.ver`, THE SYSTEM SHALL show "Métricas" as the first sidebar entry and render the Métricas page with breadcrumb `Métricas`; IF the session lacks it, THEN THE SYSTEM SHALL hide the entry and ignore navigation to page `metricas`. |
| REQ-UI-002 | ubiquitous | THE SYSTEM SHALL render the three cards only from the `metricas` API responses: a three-colour donut (`#EF4444` Crítico, `#F59E0B` Bajo, `#10B981` Óptimo) with a count + percentage legend and the `sin_minimo` note; single-colour horizontal bars showing the returned `dias_cobertura` or "Sin consumo registrado"; a monetary donut with MXN values and percentages. A selector "General / FO (30 días)" / "Por Unidad (7 días)" with a Unit select SHALL drive the coverage and value cards. |
| REQ-UI-003 | ubiquitous | THE SYSTEM SHALL keep the Sección General KPIs and other pages unchanged and SHALL add no frontend or backend dependency. |

## OPS — baseline and regression
| REQ | Pattern | EARS |
|---|---|---|
| REQ-OPS-001 | ubiquitous | THE SYSTEM SHALL introduce no migration, view, index, trigger or function: Alembic head stays `0033`. |
| REQ-OPS-002 | event-driven | WHEN any `metricas` endpoint is called, THE SYSTEM SHALL write nothing: no stock, ledger, audit, idempotency or notification row changes. |
| REQ-OPS-003 | ubiquitous | THE SYSTEM SHALL answer each `metricas` endpoint within 3 s on the volume fixture of `plan.md` §6, without new indexes, and SHALL keep the full backend, SQL and frontend suites, mypy, lint and build green against the pre-season baseline. |
