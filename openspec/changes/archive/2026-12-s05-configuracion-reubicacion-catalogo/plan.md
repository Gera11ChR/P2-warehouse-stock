# Plan — S05: Configuration Navigation & Catalog Relocation

**Change ID:** `2026-12-s05-configuracion-reubicacion-catalogo` · **Status:** Checkpoint AB APPROVED 2026-12-14 (D-169) · **Implements:** `spec.md` v1.0
**Rule:** this file defines *how*. It adds no requirement.

## 1. Sequencing
Backend-first, but there is no DB or API phase. The order is T01, then T02, then T03:
- **T01** Q8 RBAC audit (read-only) plus the stock-invariance test (test-only).
- **T02** frontend relocation.
- **T03** pre-Checkpoint C sweep plus the Checkpoint C review.

T01 and T02 touch disjoint files. They still run one after the other, because each task is verified before the next one starts (`docs/Seasons.md` §2.4).

## 2. Frozen baseline (REQ-OPS-001)
- **No migration.** The operational Alembic head stays `0033` (`0033_consumo_directo_folios.py`), `app/revision.py` keeps `EXPECTED_TENANT_REVISION = "0033"`, and no `0034` is created.
- **Contract freeze verified, not re-frozen.** No route, DTO or permission code changes. `tests/test_openapi_contract.py`, `test_openapi_contract_s02.py` and `test_openapi_contract_s03.py` must pass unedited. `hashrelation/s01/`, `s02/` and `s03/` stay byte-identical. No `hashrelation/s05/` is created.
- **No `backend/app/` or `backend/alembic/` edit.** `ROUTE_PERMISSIONS`, `require_admin` and the role matrix (Q4) are untouched. The only backend path S05 adds is one test file (§4).

## 3. Frontend relocation (T02, Q9)
| File | Change |
|---|---|
| `src/auth/navAccess.ts` | `PAGE_PERMISSIONS.catalogo = ['catalogo.admin']`. Insert `'catalogo'` in `ORDEN_PAGINAS` after `'permisos'` (no role's landing page changes). |
| `src/components/Sidebar.tsx` | Append `{ label: 'Gestión de catálogo', page: 'catalogo', icon: Tags }` to `CONFIG_ITEMS`. Rewrite the T28 comment ("NO se reubica (S05)") to state the S05 relocation. |
| `src/layouts/MainLayout.tsx` | Add a lazy `GestionCatalogo` import, `LABELS.catalogo = 'Configuración / Gestión de catálogo'`, and the branch `permitida && route.page === 'catalogo'`. |
| `src/pages/GestionCatalogo.tsx` (new) | Holds the `<section>` wrapper (heading + help text) moved verbatim from `SeccionGeneral.tsx` and renders `<CatalogManagementPanel />`. It adds no logic, queries or state. |
| `src/pages/SeccionGeneral.tsx` | Delete the catalog `<section>` and the `CatalogManagementPanel` import. Adjust the comment that names the panel (≈ line 70). The `['catalogo']` query and the material selectors stay. |

- `CatalogManagementPanel.tsx`, the `useCategoriaAdmin`/`useUmAdmin`/`useCategorias`/`useUms` hooks, `services/catalog.ts`, `schemas/catalogo.ts` and `utils/permisosEtiquetas.ts` are **not edited** (REQ-CAT-001).
- **Cache coherence:** the panel's mutations already invalidate the `categorias`/`ums`/`catalogo` keys. Because `Sección General` remounts when the user navigates back to it, its selectors refetch. No new invalidation is added.
- **Tests:**
  - `layouts/__tests__/MainLayout.test.tsx`: invert the S01 assertion. `OA` now has `Usuarios`, `Permisos`, `Gestión de catálogo` (3 buttons) and the breadcrumb `Configuración / Gestión de catálogo`. `SZ`/`TC`/`PA` get no entry, and `navegar` to `catalogo` is ignored.
  - `components/__tests__/Sidebar.test.tsx` and `auth/__tests__/navAccess.test.ts`: the new key, its permission and its position in the order.
  - `components/__tests__/SeccionGeneral.test.tsx`: drop the panel mock and assert the block is absent.
  - New `pages/__tests__/GestionCatalogo.test.tsx`: the heading renders, plus the `Categorías` and `Unidades de Medida` blocks.
  - `CatalogManagementPanel.test.tsx`, `MaterialForm.test.tsx` and `FibraOptica.test.tsx` stay unedited and green.

## 4. Backend test-only evidence (T01)
- **Why it is needed (Q10, "only if strictly needed"):** no current test asserts that renaming or soft-deleting a catalog value leaves stock and movements unchanged. That leaves §S05.5 E3 and REQ-CAT-003 without an automated check.
- **File:** new `backend/tests/test_s05_catalogo_invariantes.py`, built on the existing `client_admin`/`session` fixtures, running on the private disposable cluster.
- **Steps:**
  1. Seed one material with a category and a U.M., with stock in General, in FO and in one Unidad (through the existing API/`fn_*` paths, so there are no hand-written ledger rows).
  2. Snapshot the three balances and the material's movement rows.
  3. Rename the category and the U.M., then soft-delete both.
  4. Assert the snapshots are equal and that only the catalog audit events were added.
- **Authors:** OpenCode writes the file and Codex verifies it. No `app/` code, fixture refactor or conftest change.

## 5. Q8 RBAC audit and static checks
**Q8 audit (T01, read-only).** For every `/api/v1/catalogo*` route, the audit table records four things:
- its `ROUTE_PERMISSIONS` entry;
- its handler guard (`require_admin`, conditional `require_admin`, or `assert_authenticated` only);
- which roles and ceilings can hold the required code;
- the `test_rbac_matriz.py` / `test_catalogo_admin.py` coverage.

The audit must cover these points explicitly:
- `PATCH /api/v1/catalogo/{id_lista}` (route `catalogo.admin`; handler `require_admin` only when `valor_unitario` is present);
- `DELETE /api/v1/catalogo/{id_lista}` (route layer only);
- the `crear_categoria` docstring versus the route gate (R1);
- that no `SZ`/`TC` ceiling contains `catalogo.admin` (R4).

The Coordinator records the Codex-verified result in `docs/seasontasks.md`.

**Static checks (T03).** Run from the repository root; untracked new files are listed by `git status`.
```bash
git diff --exit-code 2d76e5f -- backend/app backend/alembic hashrelation   # expect exit 0
git status --porcelain                                                        # only declared paths
ls backend/alembic/versions | grep -c '^0034' || true                         # expect 0
grep -n 'EXPECTED_TENANT_REVISION = "0033"' backend/app/revision.py           # expect 1 line
grep -rln 'CatalogManagementPanel' frontend/src --include=*.tsx | grep -v __tests__
# expect exactly: components/CatalogManagementPanel.tsx, pages/GestionCatalogo.tsx
```
After the contract suites run, delete any generated `hashrelation/s01/t25/__pycache__/` (never commit it).

## 6. Test-gate policy (owner, 2026-12-08)
Per-task gates run only the task's focused checks:
- backend: `pytest tests/<focused>` + `mypy app`;
- frontend: `pnpm test && pnpm lint && pnpm build`.

The full regression (backend `tests/`, `sql_tests/`, mypy, frontend test/lint/build) runs **once**, in T03, before Checkpoint C. Exact commands are in `tasks.md`.

## 7. Governance records (Coordinator, outside this package)
At Checkpoint AB, `docs/Seasons.md` §S05.6 gets a **status-only** amendment:
- the S05 status moves to approved/in progress;
- the Q10 multi-agent assignment is noted;
- no requirement text changes.

`docs/seasontasks.md` (D-entry) and `MEMORY.md` are updated by the Coordinator after each task. This package does not edit them.

## 8. Rollback
Revert the five frontend files and their tests, and delete `GestionCatalogo.tsx`, its test and `test_s05_catalogo_invariantes.py`. There is no data, migration or runtime state to restore.
