# Proposal — mobile-responsive: Mobile adaptation of the frontend (360px–430px)

**Change ID:** `mobile-responsive` · **Branch:** `feat/mobile-responsive` (from `P2-Implementations`, baseline `6891fce`) · **Status:** Checkpoint AB APPROVED 2026-12-17 (D1–D10, Q1–Q5); T01–T03 complete; T04–T14 executing sequentially · **Type:** standalone change (not a season)
**Governance:** `docs/constitution.md` v3 (principles 1–6), `AGENTS.md`. This change touches only `frontend/`; it adds no backend, schema, contract, dependency or authorization change.
**Companions:** `spec.md` (canonical), `EARS.md` (derived), `plan.md`, `tasks.md`.

## 1. Motivation
Operators use the DMS-TELECOM UI from mobile devices. The current layout is desktop-first: a permanent icon rail below `md`, a single-row `h-16` header, tables without consistent horizontal containment, a fixed `w-96` detail drawer, `85vh`/`90vh` dialogs, and ~84 form controls below 16px text with no 44px tap targets. At 360px–430px wide this causes clipped header controls, `main` horizontal scrolling, off-screen overlays, iOS input zoom and sub-44px targets.

This change adapts the frontend so that:
- phone-width viewports (360px–430px) are usable: collapsible navigation drawer, contained/card tables, touch-friendly controls (>=16px input text, >=44px tap targets), dialogs that fit the viewport;
- desktop (>=768px, `md` and up) layout and behavior remain unchanged;
- JS-only behavior differences (drawer state, media-query detection, table-vs-card DOM) are driven by one shared mobile-detection hook.

## 2. Current state (verified at `6891fce`)
- **Viewport/CSS:** `frontend/index.html:6` has `<meta name="viewport" content="width=device-width, initial-scale=1.0" />` (no `maximum-scale`). Tailwind 4 via `@tailwindcss/vite`; `frontend/src/index.css` is only `@import "tailwindcss";` (no `@theme`, base layer or custom utilities). Tailwind 4 emits utilities in `@layer utilities`, so plain unlayered CSS in `index.css` overrides them. Installed theme: `--breakpoint-md: 48rem` (768px).
- **Shell (`layouts/MainLayout.tsx:80,82,92`):** root `flex h-screen overflow-hidden bg-slate-100`; content column `flex min-w-0 flex-1 flex-col`; `<main className="flex-1 overflow-y-auto p-3 md:p-6">`. Consequence: the document never scrolls horizontally; wide content makes **`main` scroll sideways** (`overflow-y:auto` computes `overflow-x:auto`), and overflow beyond the header is **clipped** by root `overflow-hidden`.
- **Sidebar (`components/Sidebar.tsx:102`):** permanent rail below `md`: `w-14` (56px) → `md:w-64`; icons only below `md` (`sr-only md:not-sr-only`); no drawer/toggle/overlay. Item buttons ~36px tall. No `matchMedia` or viewport JS anywhere in `src/`.
- **Header (`components/Header.tsx:63,68,77,81,102`):** single `h-16` non-wrapping row: org chip `max-w-[10rem] shrink-0`, truncating breadcrumb, full-width search (`max-w-md`, input `text-sm`), non-shrinking right cluster (bell 36px, avatar 36px, logout ~34px). At 360px the rail leaves `main` ~280px and the header overflows/clips (logout can be cut off).
- **Breakpoints used:** `sm:` 10 · `md:` 19 (shell + `Permisos` grid) · `lg:` 4 · `xl:` 2 · arbitrary `max-[…]:` 5 (LoginPage only); no `max-md:` yet. LoginPage already collapses at 820px/580px.
- **Tables:** 19 `<table>` elements in 17 files. **5 have no horizontal containment:** `pages/Transferencias.tsx:755` and `:909` (6 columns each), `components/SeguimientoPanel.tsx:172` (2 cols), `components/ActividadesMaterialesConsumidos.tsx:96` (4 cols), plus nested `ReporteActividadDetalle` (inside the parent report scroller). 14 already use `overflow-x-auto`; only `ReferenciaPanel.tsx:210` has `relative` (a documented past `sr-only` escape bug). `InventoryTable` and `FibraOptica` tables select rows via `onClick` on `<tr>` (not keyboard/touch accessible as a control).
- **Forms/inputs:** ~84 text inputs/selects/textareas, all `text-sm` (14px) or `text-xs` (12px) → iOS zooms on focus. Control heights estimated 24–38px; icon buttons `p-1` ~24–28px; checkboxes 16px. **No interactive control reaches 44px.**
- **Dialogs/overlays:** `Modal` (no `role="dialog"`, no focus trap/Escape; overlay no padding; `max-h-[85vh]`), `ConfirmDialog` (no overlay padding, no max-h/scroll), `AdminDialog` (padding, `max-h-[90vh]`), `OperadorRapidoDialog` (no overlay padding, `max-h-[90vh]`, fixed footer), `MaterialDetailDrawer` (`fixed w-96` = 384px > 360px), `NotificationBell` panel (`w-80`, anchored to bell → clips left at 360px), `ToastContainer` (`fixed bottom-4 right-4`, no left inset/wrap). All use `vh`, not `dvh`.
- **At-risk rows/toolbars:** `FilterToolbar.tsx:91` and `FibraOptica.tsx:262` (`ml-auto flex gap-2` action groups don't wrap), `SeccionGeneral` pager, `InventarioPorEquipos` header/select rows, `ReporteSubseccion`/`ReporteDocumentoSelector` 12rem minimums, Metricas/KpiCards long values, admin pages long identifiers, `ActividadesPanel` explicit tracks, `Seguimiento*Form` narrow rows.
- **Tests/toolchain:** Vitest + jsdom + Testing Library; `src/test/setup.ts` imports jest-dom only. **jsdom lacks `matchMedia`** and **loads no Tailwind CSS** (CSS-hidden elements remain in the accessibility tree). Constraining tests: `Sidebar.test` expects exactly 6 buttons, one bare `aside` with logo first, one unnamed `navigation`; `MainLayout.test`/`App.test` compare exact button lists inside `nav "Navegación principal"` and require one such nav; `Header.test` requires search placeholder + `Ctrl + K`; `ReporteDocumentoSelector.test` asserts class names (`flex-wrap`, `min-w-48 flex-1`). No `useIsMobile`/`matchMedia` helper exists.
- **Tooling available (checked, not executed):** Node 24.22.1, pnpm 11.28.5, local eslint/tsc/vite/vitest/playwright; Playwright 1.64.1 Chromium executable is present on disk. No Playwright runner exists yet.

## 3. Change
- **R0 — Prerequisites (Codex):** shared hook `frontend/src/hooks/useIsMobile.ts` (query `(min-width: 48rem)` inverted, `useSyncExternalStore`, default desktop when `matchMedia` is absent, change subscription + cleanup); test helper `frontend/src/test/matchMedia.ts`; hook tests; `frontend/src/index.css` gains an unlayered mobile-only rule setting text inputs/selects/textareas to 16px and a `tap` utility (`min-height/min-width: 2.75rem` inside the mobile media query). Codex owns `index.css`.
- **R1 — Mobile shell and drawer (Claude):** below `md` the rail is replaced by a left off-canvas drawer opened from a header button; overlay, `useDialogA11y` (focus trap, Escape, focus restore), close-on-navigate, `aria-expanded`/`aria-controls`, `max-md:h-dvh`; single `<aside>`/single `<nav>` reused (close button outside `<nav>`, rendered only with an opt-in prop; trigger rendered only when `MainLayout` passes it on mobile) so desktop DOM and existing tests are unchanged.
- **R2 — Header satellites (Claude):** mobile two-row header layout (menu · org chip · breadcrumb · actions; search on its own full-width row); viewport-anchored `NotificationBell` panel; inset/wrapping `ToastContainer`.
- **R3 — Dialogs (Claude):** mobile overlay padding, `dvh`-bounded panels with internal scroll, reachable actions, `tap` on buttons, `MaterialDetailDrawer` `w-full` (max `w-96`) with `min-h-0` scroll body.
- **R4 — Table containment (Claude):** add `relative overflow-x-auto` wrappers to the unwrapped tables; add `relative` to existing wrappers; `Transferencias` both tables get wrappers at minimum.
- **R5 — Operator table cards (Claude, JS-gated via `useIsMobile`, default desktop DOM):** cards (`<ul>` + `<dl>`, real ≥44px buttons, row selection as button) instead of `<table>` for the 5 operator tables: `InventoryTable`, `FibraOptica`, `EquipoInventoryTable`, `Transferencias` available stock and history. Reports/admin tables keep contained horizontal scroll. (If the owner prefers lower risk: S-only is phase 1 of this same task; cards are an optional follow-up.)
- **R6 — Toolbars/page rows (Claude):** wrapping action groups, stacked pager/select rows, wrapping detail rows for `FilterToolbar`, `FibraOptica`, `InventarioPorEquipos`, `SeccionGeneral`, `CatalogManagementPanel`, `EquipoForm`.
- **R7 — Tap targets (Claude):** add the shared `tap` utility and mobile padding to interactive controls (forms, dialogs, tables' action buttons, tabs, cart, admin pages).
- **R8 — Data-dependent overflow fixes (Codex):** `max-md:`/`minmax(0,1fr)`/`min-w-0`/`wrap-anywhere` fixes for report filters and nested detail tables, `ActividadesPanel` grid, `Metricas`/`KpiCards`, `Plataforma`, `Auditoria`, `Usuarios`, `Permisos`, `UnidadConsultaDetalle`, `Seguimiento*Form`.
- **R9 — Verification tooling (Codex):** `frontend/scripts/check-mobile-overflow.mjs` (standalone ESM using existing `playwright` devDependency against `pnpm preview`, API fixtures via `context.route`), viewport matrix 360×640 / 430×932 / 1280×800 / 767–768 parity, overflow assertions on `main` + bounding boxes (not only `documentElement`), 16px/44px computed checks, desktop screenshot/bounding-box check; `pnpm lint`, `pnpm build`, targeted/full `pnpm test`.
- **Independent verification:** read-only verifier over the diff and evidence; then owner approval before integration in `P2-Test_Imp`.
- **No:** backend/API/contract/schema/dependency/lockfile changes; no redesign; no label/identifier translation.

## 4. Out of scope
- Any backend, API contract (`hashrelation/` snapshots), DB schema/migration, stock logic, permission or tenant-isolation change.
- New dependencies or lockfile/`package.json`/`pyproject.toml` changes; downloading Playwright browser binaries or other installs (owner approval needed if required).
- Visual redesign/rebranding of the desktop UI; changing Spanish UI labels or technical identifiers; changing the state-based navigation model.
- Native apps, PWA/service worker, tablet-specific layouts (768–1023px stays desktop-like), `Modal` accessibility rework that would change desktop behavior (separate decision D10).
- Auth-adjacent changes such as `autoComplete="one-time-code"` on TOTP fields (owner decision Q3).

## 5. Risks
- **Desktop regressions.** Mitigation: mobile changes added only as `max-md:` variants (Tailwind 4 `@media (width < 48rem)`), base/`md:` classes preserved; `useIsMobile` defaults to desktop in jsdom; desktop viewport check at 1280px; existing tests green with no assertion edits.
- **Duplicate DOM breaking tests.** jsdom loads no CSS, so CSS-hidden dual renders would duplicate buttons/text. Mitigation: JS-gated rendering (`useIsMobile` default desktop), opt-in props, single reused sidebar/nav.
- **Overflow metric false PASS.** Root `overflow-hidden` means `documentElement` never overflows; `main` scrolls sideways and header clips. Mitigation: measure `main` scrollWidth and visible element bounding boxes (REQ-OVF-001).
- **Global input rule side effects.** Narrow fixed-width inputs (`Plataforma:303 w-20`, `Transferencias:115 w-24`, `ReferenciaPanel w-28`, `Seguimiento*Form w-28/w-32`, `Auditoria:108 w-32`) may get cramped at 16px. Mitigation: re-check in browser matrix; owner may choose per-component classes instead (D5).
- **`index.css` shared between Codex and Claude.** Mitigation: Codex owns it; Claude requests additions (Q2).
- **Top-z overlays:** drawer z-50/overlay z-40 vs `MaterialDetailDrawer` z-40 and dialogs; drawer closes before dialogs open. Verify stacking in browser.
- **iOS-only behavior** (dvh, keyboard, native selects/dates, pinch zoom) cannot be fully verified in Chromium; Playwright WebKit requires binary download (owner approval) or manual device check.
- **Test flakiness under load:** `App.test`/`LoginPage` timing sensitive; run suites sequentially; `pnpm test -- <filter>` ignores filters (use `pnpm vitest run <paths>`).
- **New files:** hook, test helper, tests, optional `check-mobile-overflow.mjs` and optional `FibraInventoryTable.tsx` extraction — owner decision Q1.

## 6. Owner decisions — Checkpoint AB APPROVED 2026-12-17
| # | Decision | APPROVED (2026-12-17) |
|---|---|---|
| D1 | Mobile breakpoint | Single `md` (768px) breakpoint using `max-md:` additions only |
| D2 | Rail below `md` | Remove the 56px icon rail below 768px and replace it with a drawer reusing the single `<aside>/<nav>` and `useDialogA11y` |
| D3 | Table strategy | Hybrid: scroll wrappers on all unwrapped tables first, then JS-gated card views (defaulting to desktop in tests) for the 5 operator tables |
| D4 | Mobile header search | Two-row mobile header so search, org chip and logout never clip at 360px |
| D5 | >=16px inputs | One global CSS rule in `index.css` setting inputs to 16px on mobile to prevent iOS zoom |
| D6 | 44px tap targets | Shared 44px tap class applied to interactive controls |
| D7 | Drawer a11y | `role="dialog"` + `useDialogA11y`, with opt-in trigger/close props so existing Sidebar/layout tests pass unchanged |
| D8 | Overflow metric (REQ-OVF-001) | Measure `main.scrollWidth` and element bounding boxes (already reflected in `spec.md` v1) |
| D9 | Tablets 768–1023px | Leave tablet layouts unchanged |
| D10 | `Modal` a11y | Defer desktop `Modal` a11y refactors out of scope; only adjust mobile padding and `dvh` heights |
| Q1 | New files | Allowed as specified: `useIsMobile.ts`, `test/matchMedia.ts`, `scripts/check-mobile-overflow.mjs` (plus test files; keep FibraOptica cards inline) |
| Q2 | `index.css` owner | Codex owns `index.css` in T04 |
| Q3 | TOTP autofill | Keep existing behavior out of scope unless needed for the 16px rule |
| Q4 | Dialog look | Centered dialogs with screen-edge padding and `dvh` heights (no bottom sheets yet) |
| Q5 | Playwright WebKit | Skip WebKit; use installed Chromium at 360px, 430px, 767px, 768px and 1280px |

**Execution governance.** Multi-agent workflow per `tasks.md` §0: Pi coordinates and makes every git write; Claude executes UI/shell/table/form/dialog refactors; Codex executes hook, `index.css` prerequisites, targeted overflow fixes and verification; an independent read-only verifier reviews the diff. Checkpoint AB approves T04–T14 in the planned order; commits/merges/pushes remain owner-authorized gates.
