# Plan — S06: Real Analytical Metrics Dashboard

**Change ID:** `2026-12-s06-metricas-analiticas` · **Status:** Checkpoint AB APPROVED 2026-12-15 (D-177) · Checkpoint C APPROVED (D-185) · ARCHIVED · **Implements:** `spec.md` v1.0
**Rule:** this file defines *how*. It adds no requirement.

## 1. Sequencing (Backend-First)
`T01` backend (service, routes, RBAC, tests) → **OWNER GATE: contract diff** → `T01` contract freeze → `T02` frontend → `T03` independent verification + Checkpoint C. The frontend starts only after the S06 contract is frozen (`docs/Seasons.md` §2.2). Each task is verified before the next one starts (§2.4).

## 2. Frozen baseline (REQ-OPS-001)
- **No migration.** The operational Alembic head stays `0033`, `EXPECTED_TENANT_REVISION = "0033"`, no `0034`. `backend/alembic/` and `backend/alembic_control/` are untouched. There is no view, index, trigger or `fn_*`.
- **Why no control-DB change:** `effective_permissions()` = role initial set ∪ (grants ∩ ceiling). Adding `metricas.ver` to the code sets makes it effective for existing SZ/TC accounts. `account_permissions` keeps only extra grants.
- **No new dependency** (`pyproject.toml`, `uv.lock`, `package.json`, `pnpm-lock.yaml` unchanged).

## 3. Backend (T01)
| File | Change |
|---|---|
| `app/services/metricas.py` (new) | Three async read functions: `estado_stock`, `cobertura`, `valor_categoria`. Each runs one `text()` SQL statement (§4) on the tenant `AsyncSession`. All arithmetic, rounding and ordering happen in PostgreSQL `NUMERIC`. No writes, no `fn_*` mutation calls. |
| `app/schemas/metricas.py` (new) | Pydantic v2 output models (`extra="forbid"`) for §4.6 of `spec.md`. `Decimal` fields are serialized as JSON numbers, like `ResumenGeneralOut`. `scope` is a `Literal["general_fo","unidad"]`. |
| `app/api/v1/metricas.py` (new) | Router prefix `/metricas`, three `GET` handlers. Each handler: `assert_authenticated` → scope validation (422) → §4.5 check (`principal` permissions; for `unidad`: `assert_equipo_access`, then an OA existence/`is_active` check → 404) → service call. |
| `app/main.py` | Register `metricas.router` in the authorized router tuple. |
| `app/auth/permissions.py` | Add `Permission.METRICAS_VER = "metricas.ver"` to `_OA_FIXED`, `_SZ_INITIAL` and `_TC_INITIAL` (the ceilings inherit it from the initial sets). Add three `ROUTE_PERMISSIONS` rows `{METRICAS_VER}`. No `ROUTE_MFA` and no `ROUTES_REQUIRE_ALL_PERMISSIONS` entry: the `inv_general.ver` ∧ `inv_fo.ver` rule depends on `scope`, so the handler enforces it. |

**Tests (T01):**
- `tests/test_s06_metricas.py` (new): covers every STK/COB/VAL/SEC/API/OPS AC except API-002.1 and OPS-003.2.
  - **In-window events:** created through the existing `fn_*`/API paths, so `now()` stamps them inside the window.
  - **Back-dated events** (e.g. a `TEAMS` confirmed 31 days ago, a closure 8 days ago): test-only direct `INSERT`s on the disposable cluster, with explicit timestamps relative to `now()`. Header, lines and the `TEAMS_TRANSFERENCIA` event (or `seguimientos.closed_at`) are written consistently.
  - No `UPDATE` of append-only tables, no wall-clock sleeps.
  - The same direct-insert technique is used for the volume probe (§6).
- `tests/test_permissions_matrix.py`: the expected SZ/TC sets stay derived from the archived S01 matrix, **plus** an explicit constant `_S06_DELTA = {"metricas.ver"}` that cites `spec.md` REQ-SEC-001. `len(ALL_PERMISSIONS)` goes from 24 to 25. The archived S01 `spec.md` is **never** edited.
- `tests/test_rbac_matriz.py`: include the three routes in the explicit route inventory and the role/route matrix (PA 403; OA 200).
- `frontend/src/utils/permisosEtiquetas.ts` and `frontend/src/test/permisosPorRol.ts` are **T02** files (label `'metricas.ver': 'Métricas: ver'`).

## 4. Read-model source lineage
| Metric | Source rows | Joins / filters | Output |
|---|---|---|---|
| A | `inventario_almacen` ia, `inventario_fibra` f | ia ⋈ `secciones` s (`s.tipo='GENERAL' AND s.is_active`); both ⋈ `catalogo_materiales` c (`c.is_active`) | `fn_estado_stock(stock_actual, c.stock_minimo)` → counts per state; `SIN_MINIMO` counted apart |
| B `general_fo` | positions as A | outflow CTE: `movimientos_detalle` md ⋈ `movimientos_cabecera` mc (`tipo_movimiento='TEAMS' AND estado='CONFIRMADO'`); `origen = COALESCE(md.origen_almacen_id, mc.origen_almacen_id)` ⋈ `secciones` for its `tipo`; confirmation instant = `min(ae.created_at)` of `auditoria_eventos` ae (`tipo_accion='TEAMS_TRANSFERENCIA'`, `ae.detalles->>'movimiento_id' = mc.id::text`) in `[desde, hasta)`; a GENERAL origin matches `(almacen_id, material_id)`, an FO origin matches the FO position | LEFT JOIN positions ⋈ outflow → `salidas_ventana`, `/30`, days or flag |
| B `unidad` | `inventario_equipos` ie (`equipo_id = :N`) | ⋈ c (`c.is_active`); outflow CTE: `seguimiento_items` si ⋈ `seguimientos` sg (`sg.estado='CERRADA' AND sg.equipo_id=:N AND sg.closed_at` in window) | `/7`, days or flag |
| C `general_fo` | `inventario_almacen` (active GENERAL sections) + `inventario_fibra` | Σ stock per material (`UNION ALL` then `GROUP BY material_id`), ⋈ c (soft-deleted included) LEFT ⋈ `categorias` | `Σ(stock × c.valor_unitario)` per `c.categoria_id`, `valor > 0` only; total via window `SUM` |
| C `unidad` | `inventario_equipos` (`equipo_id=:N`) | same | same |

- **Window bounds:** computed once per statement as SQL parameters from `REPORTES_TZ` (`app.config`), as in `services/folios.py`. `generated_at = hasta`.
- **Driving the audit join efficiently:** scan the `TEAMS_TRANSFERENCIA` events in the window and reach `mc` by primary key through `(ae.detalles->>'movimiento_id')::int`, rather than scanning all headers. The §6 probe measures this; an index is only proposed to the owner if the probe fails.
- **Rounding:** `ROUND(x, 3)` / `ROUND(x, 1)` happen in SQL on exact `NUMERIC`. PostgreSQL `ROUND(numeric)` rounds half away from zero, which equals half-up for these non-negative values. Percentages and days divide only when the denominator is `> 0` (`CASE`/`NULLIF`), so there is never a division error.

## 5. Contract freeze (T01, owner gate) — REQ-API-002
1. Export the live OpenAPI. Compute the diff against `hashrelation/s03/t05/openapi.snapshot.json`. Expected: exactly `+3` operations (`GET /api/v1/metricas/estado-stock|cobertura|valor-categoria`) and their new schemas; zero changed or removed items.
2. **STOP — OWNER GATE.** Hand the diff to the owner. Freeze only after approval.
3. Write `hashrelation/s06/t01/`:
   - `openapi.export.json` and `openapi.snapshot.json`;
   - `t01.approval.json` (`approved_before_freeze: true`, S03 snapshot sha256, approved live-export sha256, approved changes);
   - `t01.contract-diff.json`;
   - `t01.artifacts.sha256`.
4. New `tests/test_openapi_contract_s06.py`, modelled on the S03 suite:
   - the historical `s01/s02/s03` artifacts are unchanged (hash map);
   - snapshot integrity;
   - the approved diff reconstructs the live export.
5. `tests/test_openapi_contract_s03.py` loses only its live-export reconstruction test (moved to S06), as `test_openapi_contract_s02.py` did at S03/T05. Its historical-artifact checks stay.
6. Delete any generated `hashrelation/**/__pycache__/` (never committed).

## 6. Volume probe (T01) — REQ-OPS-003
- **Where:** in `test_s06_metricas.py`, marked `@pytest.mark.slow` only if that marker already exists; otherwise unmarked. It runs on the private cluster.
- **Seed** (direct test-only `INSERT … SELECT generate_series`, disposable DB only):
  - 2,000 materials in 10 categories;
  - 2,000 General + 2,000 FO positions;
  - 50 Units × 200 positions;
  - 20,000 confirmed `TEAMS` lines with their `TEAMS_TRANSFERENCIA` events, spread over 60 days;
  - 20,000 `CERRADA` closure items spread over 14 days.
- **Assert:** each endpoint and scope returns 200 within **3 s**; print the timings for the evidence record.
- **On failure:** STOP. Report the `EXPLAIN ANALYZE` to the Coordinator. An index is a schema change, so it needs owner approval (Q1).

## 7. Frontend (T02)
| File | Change |
|---|---|
| `src/services/metricas.ts` (new) | `getEstadoStock()`, `getCobertura(scope, equipoId?)`, `getValorCategoria(scope, equipoId?)` via the existing `api` client. |
| `src/schemas/metricas.ts` (new) | Zod schemas mirroring the frozen S06 snapshot. Responses are parsed, and a parse failure is shown as an error. |
| `src/hooks/useMetricas.ts` (new) + `hooks/queryKeys.ts` | Three TanStack Query hooks; keys `['metricas', 'estado-stock']`, `['metricas', 'cobertura', scope, equipoId]`, `['metricas', 'valor-categoria', scope, equipoId]`. Default `staleTime`; no polling. |
| `src/pages/Metricas.tsx` (new) | Three cards and the scope selector + Unit `<select>` (from the existing `listEquipos`, already server-scoped). Charts are inline SVG (donut via `stroke-dasharray`) and Tailwind bars whose width is `dias / max(dias)`. Number formatting is display-only: `Intl.NumberFormat('es-MX', {minimumFractionDigits: 2, maximumFractionDigits: 2})` for MXN; days and percentages are printed as returned. A short rounding note sits under the value donut. Without both `inv_general.ver` and `inv_fo.ver` (read from the session permissions), the page omits the Estado de stock card and the General/FO option. |
| `src/auth/navAccess.ts` | `PAGE_PERMISSIONS.metricas = ['metricas.ver']`; append `'metricas'` to `ORDEN_PAGINAS` after `'auditoria'` (D6). |
| `src/components/Sidebar.tsx` | Prepend `{ label: 'Métricas', page: 'metricas', icon: BarChart3 }` (lucide) to `NAV_ITEMS`. |
| `src/layouts/MainLayout.tsx` | Lazy `Metricas` import, `LABELS.metricas = 'Métricas'`, render branch. |
| `src/utils/permisosEtiquetas.ts` | `'metricas.ver': 'Métricas: ver'`. |
| `src/test/permisosPorRol.ts` | Add `metricas.ver` to OA, SZ and TC. |

- **Not edited:** `KpiCards.tsx`, `SeccionGeneral.tsx` and their tests (REQ-UI-003).
- **Tests:**
  - new `pages/__tests__/Metricas.test.tsx` (UI-002.1, UI-002.2, VAL-003.2);
  - new `services/__tests__/metricas.test.ts` (request params + Zod parse);
  - `MainLayout.test.tsx`, `Sidebar.test.tsx`, `navAccess.test.ts` (UI-001.1: entry first, PA rejected, landing pages unchanged).

## 8. Static checks (T03)
```bash
git diff --exit-code 5c7b297 -- backend/alembic backend/alembic_control hashrelation/s01 hashrelation/s02 hashrelation/s03   # exit 0
git diff --exit-code 5c7b297 -- backend/pyproject.toml backend/uv.lock frontend/package.json frontend/pnpm-lock.yaml        # exit 0
git diff --exit-code 5c7b297 -- frontend/src/components/KpiCards.tsx frontend/src/pages/SeccionGeneral.tsx                 # exit 0
ls backend/alembic/versions | grep -c '^0034' || true                                       # 0
grep -n 'EXPECTED_TENANT_REVISION = "0033"' backend/app/revision.py                          # 1 line
grep -rnE 'INSERT|UPDATE|DELETE|fn_(procesar|cancelar|ajustar|cargar|cerrar)' backend/app/services/metricas.py   # no match
grep -rnE '18 días|30\+ d|ONU Huawei|350,000' frontend/src --include=*.tsx | grep -v __tests__                  # no match
git status --porcelain                                                                        # only declared paths
```

## 9. Test-gate policy (owner, 2026-12-08; `docs/Seasons.md` §2.5)
Per-task gates run only the task's focused checks (`tasks.md`). The full regression (backend `tests/`, `sql_tests/`, mypy, frontend test/lint/build) runs **once**, in T03, before Checkpoint C.

## 10. Governance records (Coordinator, outside this package)
- At Checkpoint AB, `docs/Seasons.md` gets a **status-only** amendment:
  - §S06.6 records the Q12 multi-agent tier;
  - the §2.5 S06 row notes "multi-agent per owner decision (D-176), replaces single-agent";
  - no requirement text changes.
- `docs/seasontasks.md` (D-entry, §C, §I checklist) and `MEMORY.md` are updated by Pi after each task. This package does not edit them.

## 11. Rollback
Revert the T01/T02 files and delete the new files (`metricas.py` ×2 + router, tests, `hashrelation/s06/`, frontend page/service/schema/hook/tests). There is no data, migration or runtime state to restore. S06 writes no `account_permissions` rows. After a rollback, any stored `metricas.ver` grant is ignored, because the code no longer lists it in any ceiling.
