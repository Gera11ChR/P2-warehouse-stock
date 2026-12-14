# Specification — S05: Configuration Navigation & Catalog Relocation

**Change ID:** `2026-12-s05-configuracion-reubicacion-catalogo` · **Status:** DRAFT — awaiting Checkpoint AB · **Revision:** v1.0 (2026-12-14)
**Canonical source:** this file is canonical. `ears.md` is derived from it; `plan.md` holds mechanisms; `proposal.md` holds the current-state evidence.
**Convention:** `REQ-<DOMAIN>-<NNN>`, scenarios `AC-<DOMAIN>-<NNN>.<k>`. Domains: `NAV` (navigation), `CAT` (catalog preservation), `SEC` (authorization/tenant), `OPS` (baseline/regression). `[Qn]` = owner decision in §3.

## 1. Scope (`docs/Seasons.md` S05.1)
1. Relocate the existing Gestión de catálogo (Categorías + Unidades de Medida) from `Sección General` to `Configuración`.
2. Place it alongside `Usuarios` and `Permisos` (Option C navigation, Spanish naming).
3. Preserve all records, references and operations; no duplicate catalog subsystem.
4. Authorize catalog actions by tenant and role/action; direct API calls cannot bypass checks.
5. Administrative catalog changes never edit stock or rewrite past transactions.
6. Keep read/select access to categories and U.M. in inventory forms.

## 2. Exclusions (S05.2)
No broad SKU/identity/stock remapping · no new seeded categories/U.M. · no removal or recreation of existing APIs · no global redesign of `Configuración`/`Usuarios`/`Permisos`.

## 3. Owner decisions (2026-12-14)
| # | Decision |
|---|---|
| Q1 | Pure relocation. **DB/API changes: none; existing contract verified.** |
| Q2 | Categories and U.M. are tenant-local (per-tenant operational DB); unchanged. |
| Q3 | Rename and soft-delete keep their current semantics and existing references as-is (§4); documented, no API/contract change. |
| Q4 | Role matrix unchanged: `OA` administers (`catalogo.admin`); `SZ`/`TC` keep `catalogo.ver` for selectors only; `PA` excluded. |
| Q5 | `nueva_categoria` on material create/update stays as documented pre-existing behavior; residual R1. |
| Q6 | Reactivating soft-deleted values is out of scope; residual R2. |
| Q7 | Inactive-category API behavior is documented only; residual R3. |
| Q8 | Read-only two-layer RBAC audit (`ROUTE_PERMISSIONS` vs `require_admin`, incl. `PATCH /api/v1/catalogo/{id_lista}`): OpenCode (DeepSeek 1214) audits, Codex verifies; no code/contract change without explicit owner approval. |
| Q9 | New page key `catalogo`, label "Gestión de catálogo", under `Configuración` (`Sidebar.tsx`, `navAccess.ts` `PAGE_PERMISSIONS`/`ORDEN_PAGINAS`, `MainLayout.tsx`); the old block is removed entirely from `SeccionGeneral.tsx`. |
| Q10 | Pi = Orchestrator/Coordinator; Claude = Lead Planner, all frontend + Vitest, independent Checkpoint C review; Codex = backend/DB/RBAC verification and backend gates; OpenCode (DeepSeek 1214) = bounded test boilerplate only if strictly needed + read-only audits. `docs/Seasons.md` §S05.6 is amended status-only at Checkpoint AB. |

## 4. Preserved catalog semantics (Q3, as-is)
- **Rename** (`PUT …/categorias/{id}`, `PUT …/um/{id}`): changes only `nombre`; duplicate → 409; audited by trigger. Materials point to a category by `categoria_id`, so they show the new name. Materials store U.M. as text `u_m`, so a U.M. rename does not rewrite existing materials.
- **Soft-delete** (`DELETE`): sets `is_active = FALSE` and never deletes rows (`categoria_id` FK is `ON DELETE RESTRICT`). The value leaves the active selectors. Existing materials keep their reference and readable name. Categories are idempotent (a repeat returns 204 with no new audit event).
- **Tenant-local** (Q2): both tables live in the session tenant's operational DB, which is resolved only from `principal.organization_id`.

## 5. Requirements

### 5.1 NAV — navigation

### Requirement: REQ-NAV-001 Entry under Configuración
WHEN the session holds `catalogo.admin`, THE SYSTEM SHALL show "Gestión de catálogo" in the `Configuración` group after `Usuarios` and `Permisos`, and selecting it SHALL render the existing catalog management panel with breadcrumb `Configuración / Gestión de catálogo` `[Q9]`.

#### Scenario: AC-NAV-001.1 Administrator reaches it
- **WHEN** an `OA` session renders the shell and selects "Gestión de catálogo"
- **THEN** the `Configuración` group lists `Usuarios`, `Permisos`, `Gestión de catálogo` (3 buttons), the panel's `Categorías` and `Unidades de Medida` blocks render, and the breadcrumb reads `Configuración / Gestión de catálogo`

### Requirement: REQ-NAV-002 No entry without administration permission
IF the session lacks `catalogo.admin`, THEN THE SYSTEM SHALL NOT show the entry and SHALL ignore any in-app navigation to page `catalogo` `[Q4]`.

#### Scenario: AC-NAV-002.1 SZ, TC and PA
- **WHEN** `SZ` or `TC` (with `catalogo.ver` only) or `PA` sessions render the shell, or call `navegar({ page: 'catalogo' })`
- **THEN** no "Gestión de catálogo" entry exists, `puedeVerPagina(perms, 'catalogo')` is `false`, the route does not change, and each role's other menu entries are unchanged

### Requirement: REQ-NAV-003 Old location removed
THE SYSTEM SHALL NOT render catalog management in `Sección General` `[Q9]`.

#### Scenario: AC-NAV-003.1 Sección General without the block
- **WHEN** `Sección General` renders for `OA`
- **THEN** neither the heading "Gestión de catálogo — Categorías y Unidades de Medida" nor the catalog panel is present, and `SeccionGeneral.tsx` no longer imports `CatalogManagementPanel`

### Requirement: REQ-NAV-004 Selectors preserved
WHEN a material form is opened, THE SYSTEM SHALL keep listing the active categories and U.M. from the existing read endpoints for every role that holds `catalogo.ver` and can open that form.

#### Scenario: AC-NAV-004.1 Inventory forms
- **WHEN** `MaterialForm` (Sección General) or the FO material form is opened
- **THEN** the category and U.M. selectors are populated exactly as before (existing `MaterialForm`, `SeccionGeneral` and `FibraOptica` suites green)

### 5.2 CAT — catalog preservation

### Requirement: REQ-CAT-001 Single catalog subsystem
THE SYSTEM SHALL reuse the existing `CatalogManagementPanel`, catalog hooks, services and `/api/v1/catalogo/*` endpoints unchanged, and SHALL introduce no second catalog component, hook, service, endpoint or migration `[Q1]`.

#### Scenario: AC-CAT-001.1 Same panel, one mount point
- **WHEN** the S05 diff is inspected
- **THEN** `CatalogManagementPanel.tsx`, `useCategoriaAdmin`, `useUmAdmin`, `services/catalog.ts` and `CatalogManagementPanel.test.tsx` are unchanged, and the panel is imported by exactly one page (the new `catalogo` page)

### Requirement: REQ-CAT-002 Rename and soft-delete semantics preserved
WHEN a category or U.M. is renamed or soft-deleted, THE SYSTEM SHALL behave exactly as `spec.md` §4 describes, without cascading deletes and with existing material references kept `[Q3]`.

#### Scenario: AC-CAT-002.1 Historical meaning kept
- **WHEN** a category used by a material is soft-deleted
- **THEN** it leaves the active selector, the material keeps `categoria_id` and the readable category name, and one `CATEGORIA_ELIMINADA` audit event is written (existing `test_catalogo_admin.py`)

### Requirement: REQ-CAT-003 Stock and ledger invariance
WHEN a category or U.M. is renamed or soft-deleted, THE SYSTEM SHALL leave every stock balance (General, FO, each Unidad) and every movement row unchanged.

#### Scenario: AC-CAT-003.1 Balances and movements identical
- **WHEN** a category and a U.M. that existing stocked materials use are renamed and then soft-deleted
- **THEN** the General, FO and Unidad balances and the movement rows of those materials are identical before and after

### 5.3 SEC — authorization and tenant

### Requirement: REQ-SEC-001 Server-side denial for non-administrators
IF an actor without `catalogo.admin` calls a category/U.M. create, rename or delete endpoint directly, THEN THE SYSTEM SHALL answer 403 and change nothing, while the read endpoints keep requiring only `catalogo.ver` `[Q4]`.

#### Scenario: AC-SEC-001.1 Direct API attempt
- **WHEN** a non-administrator calls `POST`/`PUT`/`DELETE` on `/api/v1/catalogo/categorias…` or `/api/v1/catalogo/um…`
- **THEN** the response is 403 and no row changes (existing `test_catalogo_admin.py` SEC-001 and `test_rbac_matriz.py`)

#### Scenario: AC-SEC-001.2 Two-layer consistency audit
- **WHEN** the Q8 read-only audit compares `ROUTE_PERMISSIONS` with handler checks for every `/api/v1/catalogo*` route, including `PATCH /api/v1/catalogo/{id_lista}`
- **THEN** a Codex-verified report lists each route's layers and either records no inconsistency or raises findings to the owner, with zero code/contract change

### Requirement: REQ-SEC-002 Tenant-local catalog
THE SYSTEM SHALL read and write categories and U.M. only in the operational DB of the session's tenant `[Q2]`.

#### Scenario: AC-SEC-002.1 Isolation
- **WHEN** the tenant-isolation suite runs
- **THEN** catalog data of tenant A is neither visible nor writable from tenant B (existing `test_aislamiento_tenants.py` green)

### 5.4 OPS — baseline and regression

### Requirement: REQ-OPS-001 No DB/API change
THE SYSTEM SHALL introduce no migration, schema, backend `app/` or OpenAPI change: Alembic head stays `0033`, and `hashrelation/s01..s03/` stay byte-identical `[Q1]`.

#### Scenario: AC-OPS-001.1 Frozen baseline
- **WHEN** the S05 diff is compared with `2d76e5f`
- **THEN** `EXPECTED_TENANT_REVISION == "0033"`, no `0034` exists, `backend/app/`, `backend/alembic/` and `hashrelation/` are unchanged, and the three OpenAPI contract suites pass unedited

### Requirement: REQ-OPS-002 Regression green
THE SYSTEM SHALL keep the backend, SQL and frontend suites, mypy, lint and build green against the pre-season baseline.

#### Scenario: AC-OPS-002.1 Full regression
- **WHEN** the full regression runs once before Checkpoint C
- **THEN** every suite passes, and the counts change only by the S05 test deltas

## 6. Residual register (no change in S05)
| ID | Item | Disposition |
|---|---|---|
| R1 (Q5) | `nueva_categoria` on `POST /catalogo` and `PATCH /catalogo/{id_lista}` can create a category through the material route and reuses an exact-name match even if it is inactive. The `crear_categoria` docstring says this path "stays available to regular actors", but `ROUTE_PERMISSIONS` gates both routes with `catalogo.admin`. | Pre-existing; candidate for future hardening; the docstring/gate mismatch goes to the Q8 audit. |
| R2 (Q6) | A soft-deleted category/U.M. cannot be reactivated from the API/UI, and re-creating the same name hits the unique constraint (409). | Out of scope; OpenAPI/`hashrelation/` frozen. |
| R3 (Q7) | `GET …/categorias` lists only active ones, but `_validar_categoria` checks existence only, so a material can still be saved with an inactive `categoria_id`, and an inactive category can still be renamed (`PUT`). U.M. differs: an inactive name is rejected (422). | Documented only. |
| R4 | Two RBAC layers (route permission + `require_admin`) can diverge if a ceiling ever grants `catalogo.admin` to `SZ`/`TC`. | Q8 audit (AC-SEC-001.2); owner decides on findings. |

## 7. Acceptance evidence (`docs/Seasons.md` §S05.5)
§S05.5 lists four bullets plus the ready-for-approval definition (counted here as E5). Each has at least one automated check:

| # | §S05.5 evidence | ACs | Automated check(s) |
|---|---|---|---|
| E1 | Admin reaches Gestión de catálogo under Configuración; old entry removed; selectors kept | NAV-001.1, NAV-002.1, NAV-003.1, NAV-004.1 | `MainLayout.test.tsx`, `Sidebar.test.tsx`, `navAccess.test.ts`, `SeccionGeneral.test.tsx`, `MaterialForm.test.tsx`, `FibraOptica.test.tsx` |
| E2 | Records and relationships intact; prohibited roles cannot create/edit/delete via URL or API | CAT-002.1, SEC-001.1, SEC-001.2, SEC-002.1, NAV-002.1 | `test_catalogo_admin.py`, `test_rbac_matriz.py`, `test_permissions_matrix.py`, `test_aislamiento_tenants.py`; "URL" = guarded `navegar()` (no URL router), asserted in `MainLayout.test.tsx` |
| E3 | Historical materials retain meaning; stock and movements unchanged | CAT-002.1, CAT-003.1 | `test_catalogo_admin.py` (soft-delete history), new `test_s05_catalogo_invariantes.py` |
| E4 | No duplicated service, migration or inconsistent screen | CAT-001.1, OPS-001.1 | `test_openapi_contract*.py` (3 suites), `CatalogManagementPanel.test.tsx` unedited, scripted diff/grep check (`plan.md` §5) |
| E5 | Ready-for-approval: minimal diff, operations preserved, permission/stock regression green | OPS-002.1 | full backend + `sql_tests` + mypy + frontend test/lint/build (T03) |
