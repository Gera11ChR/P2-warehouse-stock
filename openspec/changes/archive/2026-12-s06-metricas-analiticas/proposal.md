# Proposal — S06: Real Analytical Metrics Dashboard

**Change ID:** `2026-12-s06-metricas-analiticas` · **Branch:** `S06` (from `P2-Implementations` `5c7b297`) · **Status:** Checkpoint AB APPROVED 2026-12-15 (D-177) · Checkpoint C APPROVED (D-185) · ARCHIVED · **Tier:** multi-agent per owner decision Q12 (stricter than the SINGLE-AGENT row of `docs/Seasons.md` §2.5)
**Governance:** Constitution v3, `AGENTS.md`, `docs/Seasons.md` §8 (S06.1–S06.6), owner decisions Q1–Q12 (`docs/seasontasks.md` D-176).
**Companions:** `spec.md` (canonical), `ears.md` (derived), `plan.md`, `tasks.md`.

## 1. Motivation
The Option C design asks for a **Métricas** view with three charts: stock health, days of coverage and inventory value by category. Today only the five Sección General KPIs exist. S06 adds the three metrics, computed from committed data. It uses no demo figures and does not change any stock transaction.

## 2. Current state (verified at `5c7b297`)
- **Stock positions:** `inventario_almacen` (per section; `secciones.tipo IN ('GENERAL','FO')`), `inventario_fibra` (one FO row per material), `inventario_equipos` (per Unit). All are `NUMERIC(12,3)` with `CHECK >= 0`.
- **Health thresholds:** `fn_estado_stock(stock, minimo)` (migration `0032`) returns `SIN_MINIMO`, `CRITICO` (`stock <= min`), `BAJO` (`<= min × 1.25`) or `OPTIMO`. General and FO use `catalogo_materiales.stock_minimo`.
- **Outflows:** `TEAMS` lines in `movimientos_detalle`. The effective origin is `COALESCE(md.origen_almacen_id, c.origen_almacen_id)`; an `FO` origin decrements `inventario_fibra`. `movimientos_cabecera` has **no confirmation timestamp**: `fn_procesar_movimiento` sets `estado='CONFIRMADO'` without touching `updated_at`. Each confirmed line writes one `TEAMS_TRANSFERENCIA` audit event, and S02 notifications already use that event as the confirmation instant.
- **Unit consumption:** `seguimiento_items.cantidad_consumida` of `seguimientos` with `estado='CERRADA'` and `closed_at`. It is set only by the closure functions (S03 direct closure included). There is no cancellation state for closures.
- **Valuation:** `catalogo_materiales.valor_unitario` is `NUMERIC(12,3)`, defaults to `1.000` and has `CHECK >= 0`. The existing `fn_valor_total_inventario()` KPI counts active materials only.
- **RBAC:** effective permissions are the role's initial set ∪ (grants ∩ ceiling) (`app/auth/permissions.py`). Adding a code to the SZ/TC initial set therefore needs no control-DB data change. Unit scope uses `equipos_visibles` / `assert_equipo_access` (`equipos_integrantes.account_id`).
- **Frontend:** state-based navigation (`navAccess.ts`, `Sidebar.tsx`, `MainLayout.tsx`). There is **no charting library** (dependencies: React, TanStack Query, axios, zod, lucide, Tailwind).

## 3. Change
- **Backend:** a new read-only `app/services/metricas.py` (SQL aggregation), three `GET /api/v1/metricas/*` routes, Pydantic schemas and the new permission `metricas.ver`.
- **Contract:** freeze a new `hashrelation/s06/t01/` covering exactly the three added operations. `s01..s03` stay byte-identical.
- **Frontend:** a new `Métricas` page (page key `metricas`) with a hand-written SVG donut ×2 and Tailwind horizontal bars, a scope selector and a Unit select.
- **DB:** none. No migration (head stays `0033`), view, index, cache or job.

## 4. Out of scope (S06.2 + guardrail)
- Demo or hard-coded figures; forecasting, purchase recommendations, ML.
- Any change to inventory transactions or ledgers.
- Unit stock inside the stock-health donut.
- The Design §5.2 "top KPI row" (average coverage, total capital); the value donut shows its own total.
- Coverage colour thresholds.
- Export/CSV/PDF, caches, materialized views, background workers, new chart dependencies, extra filters.
- Changes to the existing Sección General KPIs.
- The S05 residuals R1–R3.

## 5. Risks
- **Audit-join cost.** The confirmation instant comes from `auditoria_eventos` (no index on `detalles->>'movimiento_id'`, an accepted S02 residual). The T01 performance probe measures it. Adding an index needs owner approval (Q1).
- **Permission-matrix test anchored to the archived S01 spec.** `test_permissions_matrix.py` derives the SZ/TC initial sets from the archived S01 matrix. The archived spec is never edited; the test gains an explicit S06 delta (`plan.md` §3).
- **Two value totals.** Metric C includes soft-deleted materials that still hold stock (Q6); the Sección General "Valor Total" KPI does not. The two totals can differ by design, and the page states this scope.
- **Contract drift.** The S03 live-export check moves to the new S06 suite, following the S03/T05 precedent. Historical artifacts are hash-checked.
