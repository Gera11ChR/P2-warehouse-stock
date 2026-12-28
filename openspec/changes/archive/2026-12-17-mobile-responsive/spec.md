# Spec — mobile-responsive: Mobile adaptation of the frontend (360px–430px)

**Change ID:** `mobile-responsive` · **Status:** DRAFT v1 (synthesized from T01/T02 audits, 2026-12-17) — pending owner Checkpoint AB approval. Adds no backend, contract, schema, dependency or authorization requirement; frontend-only (`frontend/`).

## 1. Glossary
- **Mobile viewport:** viewport width below the `md` breakpoint (Tailwind 4 `--breakpoint-md: 48rem` = 768px at default font size); target widths 360px and 430px.
- **Desktop viewport:** viewport width >= 768px (`md` and up), including tablets 768–1023px (unchanged).
- **Mobile detection:** the shared `matchMedia`-backed hook (`useIsMobile`) used where JS behavior or DOM must differ between mobile and desktop.
- **Tap target:** an interactive control's rendered hit area (button, link, input, tab, icon action, checkbox/radio label).
- **Page overflow:** horizontal overflow of the `main` scroll container (`main.scrollWidth > main.clientWidth`) or any visible shell/overlay element extending outside the viewport (`getBoundingClientRect().right > innerWidth + 0.5` or `left < -0.5`). The document element is NOT the metric: the root is `overflow-hidden` and `main` owns horizontal scroll.
- **Contained scroll:** a table wrapped in a local `relative overflow-x-auto` region so the table scrolls inside itself without moving `main`.

## 2. Requirements

### 2.1 DET — mobile detection

### Requirement: REQ-DET-001 Shared `useIsMobile` hook
THE SYSTEM SHALL expose a single shared frontend hook `useIsMobile(): boolean` aligned with Tailwind's `md` breakpoint (`48rem` = 768px), returning `true` below 768px, `false` when `window.matchMedia` is unavailable (including jsdom's default), subscribing to media-query changes with cleanup on unmount, and never branching on viewport width anywhere else in the frontend.

#### Scenario: DET-001.1 — breakpoint detection
- GIVEN a viewport width of 375px (or 767px)
- WHEN the hook is evaluated
- THEN it returns `true`
- AND at 768px and 1024px it returns `false`

#### Scenario: DET-001.2 — missing API and subscription lifecycle
- GIVEN an environment without `window.matchMedia` (default jsdom)
- WHEN the hook is evaluated
- THEN it returns `false` (desktop default)
- AND when the media change event fires in both directions the result updates, subscriptions stay stable across rerenders, and the listener is removed on unmount (one live listener after StrictMode replay)

### 2.2 NAV — mobile navigation

### Requirement: REQ-NAV-001 Collapsible mobile navigation drawer
BELOW the `md` breakpoint, THE SYSTEM SHALL replace the permanent icon rail with an off-canvas navigation drawer opened from a header control and, AT `md` and above, SHALL render the existing permanent sidebar unchanged. While open on mobile the drawer SHALL trap focus, close on Escape, backdrop click and navigation, restore focus to the trigger, and expose `aria-expanded`/`aria-controls` on the trigger; the sidebar SHALL remain a single `<aside>` with a single `<nav aria-label="Navegación principal">` and no duplicate navigation DOM.

#### Scenario: NAV-001.1 — open, navigate, close
- GIVEN a mobile viewport on any page
- WHEN the operator opens the drawer, selects a navigation entry (or in-page navigation context target)
- THEN the destination page renders, the drawer closes, `aria-expanded` becomes `false`, and no page overflow is introduced

#### Scenario: NAV-001.2 — Escape, backdrop, focus
- GIVEN the mobile drawer is open
- WHEN the operator presses Escape or taps the backdrop
- THEN the drawer closes and focus returns to the header menu trigger

#### Scenario: NAV-001.3 — desktop unchanged and resize crossing
- GIVEN a desktop viewport (>=768px)
- WHEN the layout renders
- THEN the permanent sidebar is shown, no menu trigger, close button or overlay is rendered, and the existing desktop navigation DOM/tests are preserved
- AND crossing from an open mobile drawer to desktop removes the overlay and resets the drawer to closed on return to mobile

### 2.3 HDR — mobile header

### Requirement: REQ-HDR-001 Mobile header layout and overflow clipping
AT a mobile viewport, THE SYSTEM SHALL render the header so that the menu trigger, organization context, breadcrumb, search (when permitted), notification bell and logout control are all visible and operable without clipping or page overflow, using a wrapped two-row layout on mobile; AT `md` and above the header SHALL render as today (single row, `h-16`, existing search hint and labels).

#### Scenario: HDR-001.1 — mobile header controls reachable
- GIVEN a mobile viewport of 360px with an authenticated organization user (with and without search permission, and with a long organization name)
- WHEN the header renders
- THEN every visible header control fits within the viewport (no clipped left/right bounds), has an accessible name, and the search input is usable on its own row when permitted

### 2.4 OVF — horizontal overflow

### Requirement: REQ-OVF-001 No horizontal overflow or clipped overlays on mobile
AT a mobile viewport (360px and 430px), THE SYSTEM SHALL render every reachable page with no `main` horizontal overflow and no visible shell, dialog, drawer, notification panel or toast clipped by the viewport; the same assertions SHALL hold with populated long data (long codes, descriptions, amounts).

#### Scenario: OVF-001.1 — page walk at 360px
- GIVEN a session with access to each page and populated real-shaped data
- WHEN each page (and its sub-views/tabs) is rendered at 360px and 430px
- THEN `main.scrollWidth <= main.clientWidth` and no visible element's bounding box crosses the viewport edges

#### Scenario: OVF-001.2 — long data
- GIVEN rows with long SKUs, long category/Unit names, long comments or full formatted currency values
- WHEN the page renders at 360px
- THEN the page remains free of horizontal overflow and values remain readable (wrapped or inside a contained scroller)

### 2.5 TBL — tables

### Requirement: REQ-TBL-001 Tables adapt to mobile
AT a mobile viewport, THE SYSTEM SHALL render data tables so their content is reachable without `main` horizontal overflow: every table SHALL be contained in a local `relative overflow-x-auto` region, and the five operator tables (`InventoryTable`, `FibraOptica`, `EquipoInventoryTable`, `Transferencias` available stock, `Transferencias` history) SHALL present a mobile card list (`<ul>` + `<dl>`, row selection and actions as real buttons with >=44px targets) rendered instead of the table when mobile is detected; desktop (and jsdom's default desktop) SHALL keep the exact existing `<table>` DOM.

#### Scenario: TBL-001.1 — containment of previously unwrapped tables
- GIVEN a mobile viewport on `Transferencias`, Inventario por Unidad (Seguimiento/Actividades sub-views) and expanded report activity details
- WHEN the tables render
- THEN each table scrolls inside its own contained region, `main` does not scroll horizontally, and the last action column is reachable

#### Scenario: TBL-001.2 — operator table cards on mobile
- GIVEN a mobile viewport on Sección General, Inventario FO, Inventario por Unidad (productos) and Transferencias
- WHEN the listing renders
- THEN cards replace the `<table>`, the same handlers fire for selection/actions, labels stay Spanish, and target sizes are >=44px

#### Scenario: TBL-001.3 — desktop tables preserved
- GIVEN a desktop viewport (or the jsdom desktop default)
- WHEN the listing renders
- THEN the original `<table>` markup and existing tests are unchanged and reports/admin tables keep contained horizontal scroll

### 2.6 FRM — forms and touch targets

### Requirement: REQ-FRM-001 Touch-friendly inputs and tap targets
AT a mobile viewport, THE SYSTEM SHALL render every form input, select and textarea's text at >=16px and interactive tap targets at >=44px in their smaller dimension (via a shared mobile-only style rule/utility), without changing desktop computed styles.

#### Scenario: FRM-001.1 — inputs and targets measured
- GIVEN a mobile viewport on login, forms and dialogs
- WHEN controls are measured with computed styles
- THEN input/select/textarea font-size is >=16px and buttons, tabs, icon actions and checkbox/radio label rows have a hit area >=44px on their smaller dimension

#### Scenario: FRM-001.2 — desktop preserved
- GIVEN a desktop viewport
- WHEN the same screens render
- THEN no mobile-only `tap` sizing applies and existing input/button classes and tests are unchanged

### 2.7 DIA — dialogs and overlays

### Requirement: REQ-DIA-001 Dialogs and overlays fit the mobile viewport
AT a mobile viewport, THE SYSTEM SHALL render dialogs/modals/drawers with viewport gutters, a `dvh`-bounded panel that scrolls internally with reachable action buttons, and widths that never exceed the viewport; the material detail drawer and notification bell panel SHALL fit within 360px with no left/right clipping, and toasts SHALL be inset with wrapping text.

#### Scenario: DIA-001.1 — tall dialog and drawer fit
- GIVEN a mobile viewport (360px) and a dialog with more content than viewport height and the MaterialDetailDrawer
- WHEN each opens
- THEN its bounds stay inside the viewport, its body scrolls internally, and its action buttons remain reachable

#### Scenario: DIA-001.2 — notification panel and toast
- GIVEN a mobile viewport with a long notification title and a long toast message
- WHEN they are shown
- THEN both fit within the viewport horizontally with wrapped text and reachable dismiss controls

### 2.8 DTP — desktop preservation

### Requirement: REQ-DTP-001 Desktop layout unchanged
AT a desktop viewport (>=768px), THE SYSTEM SHALL preserve the existing layout, navigation, dialogs, tables and behavior, with mobile-only changes expressed as `max-md:`/mobile-scoped additions and the existing test suite passing without assertion edits.

#### Scenario: DTP-001.1 — desktop render and regression
- GIVEN a desktop viewport of 1280px
- WHEN the shell and representative populated pages are compared against the pre-change baseline
- THEN the permanent 256px sidebar, single-row 64px header, main padding, table proportions, dialog sizing and all existing navigation/header tests are preserved

### 2.9 OPS — operations and verification

### Requirement: REQ-OPS-001 Frontend-only, no dependency or contract change
THE SYSTEM SHALL change only `frontend/` source, styles and tests; SHALL add no dependency and edit no lockfile, `package.json`, `pyproject.toml`, backend file or `hashrelation/` snapshot; and SHALL keep all UI text Spanish and technical identifiers unchanged.

#### Scenario: OPS-001.1 — diff scope
- GIVEN the change applied
- WHEN the diff is listed
- THEN no backend, lockfile, dependency or `hashrelation/` file changed and all user-facing labels remain Spanish

### Requirement: REQ-OPS-002 Verification gates
THE SYSTEM SHALL pass frontend lint (`pnpm lint`), production build (`pnpm build`) and frontend tests (`pnpm test` plus targeted Vitest runs) with no new failure, and SHALL provide a reproducible viewport check (existing Playwright devDependency; Chromium) covering 360×640, 430×932, 1280×800 and the 767/768 boundary (overflow on `main`, element bounds, 16px/44px computed checks, desktop preservation), recording its evidence.

#### Scenario: OPS-002.1 — gates and browser evidence
- GIVEN the change applied
- WHEN the gates run sequentially
- THEN lint and build succeed, tests pass (only documented pre-existing flakes, re-run alone), and the viewport check records pass for each width in the matrix
