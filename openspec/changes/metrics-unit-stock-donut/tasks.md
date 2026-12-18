# Tasks — metrics-unit-stock-donut

Owners: codex = backend, claude = frontend. STOP points per AGENTS.md (contract gate before T03 freeze).

- [x] T00 (Coordinator/owner) SPEC GATE — LOCKED 2026-12-18: D1-A, D2-A, D3-A, D4-A, D5, D6-B, D7-A; contract dir `hashrelation/mud/t03/`.
- [ ] T01 (codex) Service + schema: templated estado-stock SQL for `general_fo`/`unidad` (D2/D3), `alertas` ordered
      (D4/D7) from the same snapshot; `EstadoStockAlertaOut`, `EstadoStockOut` fields. Traces MUD-001, MUD-003.
- [ ] T02 (codex) Route params + `_autorizar_scope`; backend tests for AC-001.1–001.6, 002.1–002.6, 003.1–003.3
      (incl. tenant isolation, PATCH `stock_minimo_local` → OPTIMO transition, stored zero, read-only).
- [ ] T03 (codex) OWNER GATE — export live OpenAPI, produce contract diff + approval for owner; after approval freeze
      `hashrelation/mud/t03/*`, add `tests/test_openapi_contract_mud.py`, move live check out of
      `tests/test_openapi_contract_s06.py`; s01/s02/s03/s06 artifacts byte-identical.
- [ ] T04 (claude) Zod schema, service, query key, `useEstadoStock(scope, equipoId, enabled)` + tests.
- [ ] T05 (claude) `Metricas.tsx`: Unidad-scoped donut on `Por Unidad`, default first Unidad, refetch on change
      (MUD-004) + tests.
- [ ] T06 (claude) Alert list INSIDE `Estado de stock (General / FO)` beside donut/summary, stacking underneath on
      narrow/mobile with no horizontal overflow (MUD-005, D6-B): rows = `#EF4444`/`#F59E0B` square + sr-only
      `Crítico`/`Bajo` + description only; `max-h-[22rem] overflow-y-auto`; empty `Sin materiales en alerta`;
      owner live-check amendment 2026-12-18: also rendered inside `Estado de stock (Unidad)` (AC-004.5); Valor stays grid cell 2 on both tabs (AC-006.1) + tests; mobile overflow check
      (`frontend/scripts/check-mobile-overflow.mjs`, Métricas both tabs at 360/430/767/768/1024/1280, against this worktree's dev/staging only).
- [ ] T07 (verifier, independent) Diff review (AC-006.1/006.2 untouched areas incl. Valor grid position), full
      `backend/tests/` (sequential), contract tests, then full `pnpm test`, `pnpm lint`, `pnpm build` run strictly inside
      `/home/gerar/P2-Implementations/frontend`; `backend/sql_tests/` skipped (no SQL/migration change). Never touch
      `/home/gerar/P2/frontend/dist`, `~/p2-local/` or `start_lan.py`/`:8443`.
- [ ] T08 (Coordinator/owner) Phase 4 — ONLY after owner review of Phase 3 (T01–T07) and explicit approval.
      `P2-Test_Imp` is NOT used and stays untouched at `fbcda24`. In `/home/gerar/P2`: create temporary branch
      `test/deploy-metrics-unit-stock-donut` from `main`, merge `feat/metrics-unit-stock-donut` into it, rebuild
      `/home/gerar/P2/frontend/dist`, live-test on `:8443`. Merge into `main` and update `MEMORY.md` ONLY after the
      owner confirms live PASS.
