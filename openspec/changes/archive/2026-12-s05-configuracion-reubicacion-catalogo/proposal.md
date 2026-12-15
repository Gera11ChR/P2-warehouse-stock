# Proposal — S05: Configuration Navigation & Catalog Relocation

**Change ID:** `2026-12-s05-configuracion-reubicacion-catalogo` · **Branch:** `S05` (from `main` `2d76e5f`) · **Status:** DRAFT — awaiting Checkpoint AB · **Tier:** multi-agent per owner decision Q10 (stricter than the SINGLE-AGENT row of `docs/Seasons.md` §2.5)
**Governance:** Constitution v3, `AGENTS.md`, `docs/Seasons.md` §7 (S05.1–S05.6), owner decisions Q1–Q10 (2026-12-14).
**Companions:** `spec.md` (canonical), `ears.md` (derived), `plan.md`, `tasks.md`.

## 1. Motivation
Catalog administration (Categorías + Unidades de Medida) sits at the bottom of `Sección General`, mixed with stock operations, while the other administrative screens (`Usuarios`, `Permisos`) live under `Configuración`. S05 moves the existing screen to `Configuración` without changing what it does, who may use it, or any data.

## 2. Current state (verified at `2d76e5f`)
- **UI:** `frontend/src/pages/SeccionGeneral.tsx` renders a `<section>` "Gestión de catálogo — Categorías y Unidades de Medida" wrapping `components/CatalogManagementPanel.tsx` (create / rename / soft-delete for both). `Sidebar.tsx` `CONFIG_ITEMS` = `Usuarios`, `Permisos`; its comment and `MainLayout.test.tsx` explicitly assert the catalog is *not* there (S01 T28 deferral to S05).
- **Navigation:** state-based, no URL router. `navAccess.ts` `PAGE_PERMISSIONS` / `ORDEN_PAGINAS` decide visibility; `MainLayout.navegar()` ignores any page the session cannot see.
- **API (complete, no gap):** `/api/v1/catalogo/categorias` and `/api/v1/catalogo/um` — `GET` (`catalogo.ver`), `POST`/`PUT`/`DELETE` (`catalogo.admin` in `ROUTE_PERMISSIONS` **and** `require_admin` in the handler). Only `OA` holds `catalogo.admin`; `SZ`/`TC` hold `catalogo.ver`; `PA` holds neither.
- **Data:** tenant-local tables `categorias` and `ums` (operational DB, `is_active` soft-delete, audited by `tg_auditar_categoria` / `tg_auditar_um`). Materials reference categories by FK `categoria_id` (`ON DELETE RESTRICT`) and U.M. by name text `u_m`.

## 3. Change
- Add page key `catalogo` labelled **"Gestión de catálogo"** under `Configuración` (after `Usuarios`, `Permisos`), visible with `catalogo.admin`; it renders the same `CatalogManagementPanel`.
- Remove the catalog block (and import) from `SeccionGeneral.tsx` completely.
- Update the affected Vitest suites; add one backend test-only invariance check (stock and movements unchanged by catalog edits) because no existing test asserts it.
- **DB/API changes: none; existing contract verified.**

## 4. Out of scope (S05.2)
No SKU/identity/stock remapping; no seeded categories/U.M.; no API removal/recreation or new endpoint; no redesign of `Configuración`/`Usuarios`/`Permisos`; no reactivation of soft-deleted values (Q6); no change to `nueva_categoria` (Q5) or inactive-category behavior (Q7); no backend `app/` code change unless the owner approves a Q8 finding.

## 5. Risks
- **Stale inventory selectors:** the panel's mutations already invalidate the `categorias`/`ums`/`catalogo` query keys; with the panel on another page, `Sección General` refetches on mount. No behavior change expected; covered by existing selector tests.
- **Two-layer RBAC drift** (route permission vs handler check): audited read-only in T01 (Q8); any finding goes to the owner, not into code.
- **Navigation regressions:** the S01 assertion "catalog not under Configuración" is intentionally inverted; all other role menus stay byte-equal.
