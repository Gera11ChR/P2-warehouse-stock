# Plan — mobile-responsive: Mobile adaptation of the frontend (360px–430px)

**Change ID:** `mobile-responsive` · **Status:** DRAFT v1 (synthesized from T01/T02 audits, 2026-12-17) · **Derived from:** `spec.md` v1. Pending owner Checkpoint AB approval.

## 1. Approach
Frontend-only; no Backend-First layers apply (no DB/API/contract change). Order:
1. **T04 (Codex)** prerequisites: `useIsMobile` hook, `matchMedia` test helper, `index.css` mobile input rule + `tap` utility.
2. **T05–T11 (Claude)** UI refactors: shell/drawer, header satellites, dialogs, table containment, card layouts, toolbars/page rows, tap targets.
3. **T12 (Codex)** data-dependent overflow fixes.
4. **T13 (Codex)** verification tooling and gates; **T14** independent verifier.
5. Owner approval; then integration in `P2-Test_Imp` (owner gate).

**Breakpoint:** single `md` = 768px (`48rem`). Mobile-only styling is written as `max-md:` variants (`@media (width < 48rem)`) **added** to existing classes; base and `md:`/`lg:`/`xl:` classes stay so desktop CSS is unchanged by construction. Where a base class is the mobile value (`Sidebar` `w-14`, `sr-only md:not-sr-only`), it is replaced only when the `md:` counterpart yields the identical desktop computed value (listed in T05).

## 2. Mobile detection (`T04`, Codex)
**File:** `frontend/src/hooks/useIsMobile.ts`.
- API: `export function useIsMobile(): boolean`. Private constant `DESKTOP_MEDIA_QUERY = '(min-width: 48rem)'`; return inverted result when `matchMedia` exists. 767px (fractional included) is mobile; 768px is desktop.
- React: `useSyncExternalStore` with stable `subscribe`, boolean `getSnapshot`, `getServerSnapshot` (returns `false`). Subscription captures one `MediaQueryList`, adds `change`, removes on cleanup; snapshot re-reads the list. Add legacy `addListener/removeListener` only if browser support requires it (not planned).
- Guards: `typeof window === 'undefined' || typeof window.matchMedia !== 'function'` → `false` (desktop). Module import safe without DOM. `main.tsx` uses client `createRoot` under `StrictMode`.
- Usage: called once in `MainLayout`; passed as props to `Header`/`Sidebar` (opt-in props) and used for table-vs-card DOM. Nothing else branches on viewport width.
- **Test helper:** `frontend/src/test/matchMedia.ts` — persistent `EventTarget`-backed stub per query (`media`, live `matches`, change add/remove, setter updating `matches` then dispatching `change`), `vi.stubGlobal` with restoration; fire inside RTL `act`; track listener counts. `src/test/setup.ts` stays unchanged (tests opt in).
- **Tests:** `frontend/src/hooks/__tests__/useIsMobile.test.tsx` — missing-API fallback, initial values, correct query string, both-direction changes, stable subscription across rerenders, deregistration on unmount, one live listener after StrictMode replay.

## 3. Mobile shell and drawer (`T05`, Claude)
**Files:** `frontend/src/layouts/MainLayout.tsx`, `frontend/src/components/Sidebar.tsx`, `frontend/src/components/Header.tsx`; new `frontend/src/layouts/__tests__/MainLayoutMobile.test.tsx`.
- `MainLayout`: `const isMobile = useIsMobile()`, `const [navAbierta, setNavAbierta] = useState(false)`, `const drawerAbierto = isMobile && navAbierta`. `navegar` also `setNavAbierta(false)` on accepted navigation (covers sidebar and `NavigationContext` links). Root: add `max-md:h-dvh`; `<main>` keeps `overflow-y-auto`; add `min-h-0` where needed.
- `Sidebar`: new optional props `id`, `mobileOpen`, `onClose`, `closeButtonRef`. Below `md` becomes fixed drawer: `max-md:fixed max-md:inset-y-0 max-md:left-0 max-md:z-50 max-md:w-72 max-md:max-w-[85vw] max-md:transition-transform max-md:duration-200 motion-reduce:transition-none`; closed adds `max-md:-translate-x-full max-md:invisible`; `max-md:h-dvh`; `overscroll-contain` on nav. Desktop `md:w-64`/`h-screen` unchanged; drop base `w-14` (drawer width below `md`, `md:w-64` at `md`). Labels visible on mobile: replace `sr-only md:not-sr-only` / `justify-center md:justify-start` / `px-2` with the desktop values as base (same computed result at `md`). Close button rendered **only when `onClose` is passed** (`Sidebar.test` keeps 6 buttons), placed in the logo header **outside `<nav>`**, `aria-label="Cerrar menú"`, `max-md:` 44×44, `md:hidden`.
- `Header`: new optional props `onOpenMenu`, `menuOpen`, `menuControlsId`; trigger rendered only when `onOpenMenu` is passed (so desktop/`Header.test` unchanged). Button: `Menu` icon, `aria-label="Abrir menú de navegación"`, `aria-expanded`, `aria-controls`, 44×44, first child of header. Mobile two-row layout: `<header>` gets `max-md:h-auto max-md:flex-wrap max-md:py-2 max-md:gap-x-2 max-md:gap-y-2`; row 1 menu · org chip (`max-md:max-w-[7rem]`) · breadcrumb (`min-w-0 max-md:flex-1`) · right cluster; row 2 search `max-md:order-last max-md:basis-full max-md:max-w-none` when `showSearch`. Org chip/search wrappers get `min-w-0`. Logout gets `max-md:min-h-11 max-md:min-w-11`.
- Overlay: `{drawerAbierto && <div aria-hidden="true" onClick={cerrar} className="fixed inset-0 z-40 bg-slate-900/40 md:hidden" />}`.
- A11y: reuse `useDialogA11y({ open: drawerAbierto, onClose: cerrar, containerRef: asideRef, initialFocusRef: closeButtonRef })` → initial focus, Tab trap, Escape, focus restoration to trigger. While open on mobile: `role="dialog" aria-modal="true" aria-label="Menú de navegación"`; closed/desktop keeps landmark. Optional `inert={drawerAbierto}` on the content column (React 19 boolean).
- **Test constraints to honor:** no button added inside `<nav>`; exactly one `nav "Navegación principal"`; bare `Sidebar`/`Header` still contain exactly one `<nav>`; logo inside `aside.firstElementChild`, logo before nav; breadcrumb `nav "Ruta actual"` preserved; search placeholder and `Ctrl + K` stay in DOM.

## 4. Header satellites (`T06`, Claude)
**Files:** `frontend/src/components/NotificationBell.tsx`, `frontend/src/components/ToastContainer.tsx`.
- Bell panel: `max-md:fixed max-md:inset-x-3 max-md:top-16 max-md:w-auto max-md:max-h-[70dvh]` (anchored to viewport, not the bell which sits inside the right cluster); long titles wrap. Desktop `absolute right-0 w-80` unchanged.
- Toasts: `max-md:left-4 max-md:right-4 max-md:items-stretch` and `max-md:max-w-none` on items; message text wraps (`break-words`/`wrap-anywhere`), dismiss control reachable. Desktop `fixed bottom-4 right-4` unchanged.

## 5. Dialogs and overlays (`T07`, Claude)
**Files:** `Modal.tsx`, `ConfirmDialog.tsx`, `AdminDialog.tsx`, `OperadorRapidoDialog.tsx`, `MaterialDetailDrawer.tsx`.
- All overlays get `max-md:p-3` gutters where missing (`Modal`, `ConfirmDialog`, `OperadorRapidoDialog`).
- Panels: `max-md:max-h-[calc(100dvh-1.5rem)]`; `flex flex-col` with `min-h-0 overflow-y-auto` body; move actions inside sticky form footers (`max-md:sticky max-md:bottom-0 max-md:bg-white max-md:pt-3`) in forms rendered in `Modal`/`AdminDialog` rather than restructuring primitives; `OperadorRapidoDialog` keeps its fixed footer; `ConfirmDialog` actions `tap`, Cancelar keeps initial focus.
- `MaterialDetailDrawer`: `max-md:w-full` (desktop `md:w-96` preserved; or `w-full max-w-96`), `min-h-0` on scrolling body, `wrap-anywhere` on dynamic values, wrapping action rows, `tap` on buttons/close.
- `tap` on dialog buttons (AdminDialog/ConfirmDialog/OperadorRapido/ElevacionTotpDialog actions). `Modal` a11y (role/trap/Escape) is a separate owner decision (D10), not part of this task unless approved.
- Mobile look: centred with padding (D4/Q4 recommendation).

## 6. Tables (`T08` containment + `T09` cards, Claude)
**T08 — containment.**
- Add `relative overflow-x-auto` wrapper to `SeguimientoPanel.tsx:172`, `ActividadesMaterialesConsumidos.tsx:96`, `Transferencias.tsx:755` and `:909`.
- Add `relative` to existing wrappers: `InventoryTable.tsx:25`, `EquipoInventoryTable.tsx:29`, `FibraOptica.tsx:303`, `ReporteEntregaTable.tsx:22`, `ReporteConsumoTable.tsx:23`, `ReporteActividadesTable.tsx:33`, `ReporteInventarioTable.tsx:21`, `Auditoria.tsx:154`, `Plataforma.tsx:209,251,318`, `Permisos.tsx:95`, `Usuarios.tsx:169` (`ReferenciaPanel.tsx:210` already has it).
- Optional `max-md:[&_th]:whitespace-nowrap`; no sticky-column requirement.

**T09 — operator table cards (JS-gated; `useIsMobile()`, default desktop DOM).**
- Order (one sub-task per file, stop-able): T09a `InventoryTable.tsx` → T09b `FibraOptica.tsx` (inline conditional; avoid new file unless Q1 allows `FibraInventoryTable.tsx`) → T09c `EquipoInventoryTable.tsx` → T09d `Transferencias.tsx` available stock → T09e `Transferencias.tsx` history.
- Each: mobile branch renders `<ul role="list">` of cards with `<dl>` label/value; selected-row state preserved; row select becomes `<button>` with `aria-pressed`/`aria-current`; inline actions are ≥44px buttons; same handlers/props/Spanish labels. Desktop branch is the current `<table>` untouched.
- New tests per component with media stub set to mobile (cards render, selection/actions call the same handlers); existing tests stay on desktop.
- Reports (`Reporte*Table`) and admin tables (`Auditoria`, `Plataforma`, `Permisos`, `Usuarios`) keep contained scroll; their action buttons get `tap`.

## 7. Toolbars and page rows (`T10`, Claude)
**Files:** `FilterToolbar.tsx`, `FibraOptica.tsx` (toolbar area only; coordinate with T09b in same file by sequencing), `InventarioPorEquipos.tsx`, `SeccionGeneral.tsx`, `CatalogManagementPanel.tsx`, `EquipoForm.tsx`.
- `FilterToolbar.tsx:91` and `FibraOptica.tsx:262`: action group `max-md:ml-0 max-md:w-full max-md:flex-wrap`, buttons `max-md:flex-1 tap`; native selects `min-w-0 w-full max-w-full` on mobile; FO SKU wraps locally.
- `InventarioPorEquipos.tsx:211,225-227,251,266`: `max-md:flex-wrap max-md:gap-2`; select row stacks below a bounded `min-w-0` selector; Unit actions reachable.
- `SeccionGeneral.tsx:348,356,360`: pager/counter `max-md:flex-wrap max-md:gap-2`; keep card clipping for rounded corners only.
- `CatalogManagementPanel.tsx:78,103-106`: rows wrap below a shrinkable name; `EquipoForm.tsx:89,98`: wrap.
- Desktop: `ml-auto`, `justify-between`, gaps and class assertions (`ActividadesPanel.test` `ml-auto`, `ReporteDocumentoSelector.test` `flex-wrap min-w-48 flex-1`) must hold.

## 8. Tap targets (`T11`, Claude)
- `index.css` `tap` utility definition and input font rule are created in T04 by Codex; Claude only **adds** `tap` / `max-md:p-2.5` classes to components (shared class constants first):
  `CampoCantidad.tsx`, `UsuarioFormDialog.tsx`, `OrganizacionFormDialog.tsx`, `LoginPage.tsx`, `Tabs.tsx`, `MaterialForm.tsx`, `FibraMaterialForm.tsx`, `EquipoForm.tsx`, `SeguimientoNuevaListaForm.tsx`, `SeguimientoCierreForm.tsx`, `ReferenciaAgregarForm.tsx`, `ReferenciaPanel.tsx`, `ActividadesFormulario.tsx`, `MaterialSelect.tsx`, `ConfigLocalForm.tsx`, `CategoriaForm.tsx`, `ReporteActividadesTable.tsx` (`BOTON`), `ReporteExportButtons.tsx`, `ReporteUnidadExportButtons.tsx`, `Transferencias.tsx` cart (`:115` input, `:122` trash), `Usuarios.tsx`, `Plataforma.tsx` (`BTN`), `Permisos.tsx`, `Auditoria.tsx`, sticky form footers inside `Modal`.
- Checkbox/radio rows: the `<label>` is the ≥44px target (`tap` + `items-center`), not the 16px box. Keep `gap-2` between targets.

## 9. Data-dependent overflow fixes (`T12`, Codex)
**Files:** `ReporteSubseccion.tsx`, `ReporteDocumentoSelector.tsx`, `ReporteActividadDetalle.tsx`, `ActividadesPanel.tsx`, `Metricas.tsx`, `KpiCards.tsx`, `Plataforma.tsx`, `Auditoria.tsx`, `Usuarios.tsx`, `Permisos.tsx`, `UnidadConsultaDetalle.tsx`, `SeguimientoNuevaListaForm.tsx`, `SeguimientoCierreForm.tsx`.
- `ReporteSubseccion`/`ReporteDocumentoSelector`: one-column mobile filter grid / full-width `min-w-0` items; 12rem minimums only at `md`; bound native date/select widths.
- `ReporteActividadDetalle`: constrain inside the parent report scroller; wrap long text/SKUs/comments; avoid nested scrolling.
- `ActividadesPanel:213`: explicit shrinkable one-column mobile track; `Metricas:227-411`, `KpiCards:91-104`: shrinkable label tracks, wrap long category/Unit names, values to second row at phone widths, bound Unit select; keep desktop currency alignment/chart widths.
- `Plataforma`, `Auditoria`, `Usuarios`, `Permisos`, `CatalogManagementPanel` (if not covered by T10), `UnidadConsultaDetalle`: bound filter fields, `minmax(0,1fr)` value tracks, local `wrap-anywhere` on long names/identifiers, audit JSON stays inside its scroller.
- `SeguimientoNuevaListaForm:298-333`, `SeguimientoCierreForm:119-132`: shrinkable grid track for selectors, `min-w-0 max-w-full`, own row for material selector with quantity/remove below.
- `LoginPage.tsx`: keep existing 820/580 behavior; fix only measured button overflow; optional `min-h-dvh` if measured.
- Desktop risks: low–medium; verify desktop rows/columns via 1280px check.

## 10. `index.css` prerequisites (`T04`, Codex owns the file)
Unlayered rules (Tailwind 4 puts utilities in `@layer utilities`, so plain CSS wins), all inside `@media (width < 48rem)`:
```css
@media (width < 48rem) {
  input:not([type="checkbox"]):not([type="radio"]):not([type="range"]),
  select,
  textarea { font-size: 1rem; }
}
@utility tap { @media (width < 48rem) { min-height: 2.75rem; min-width: 2.75rem; } }
```
Optional in the same input rule: `min-height: 2.75rem`. Desktop untouched; no test asserts input font classes. Re-check narrow fixed-width inputs (`Plataforma:303 w-20`, `Transferencias:115 w-24`, `ReferenciaPanel w-28`, `Seguimiento*Form w-28/w-32`, `Auditoria:108 w-32`) in the browser matrix.

## 11. Verification (`T13`, Codex; scenarios traced in `tasks.md` §2)
**Commands (sequential):**
```bash
cd frontend
pnpm vitest run <targeted test paths>   # pnpm test -- <filter> ignores filters
pnpm lint
pnpm build
pnpm test
```
**Browser check:** `frontend/scripts/check-mobile-overflow.mjs` (standalone ESM importing `chromium` from the existing `playwright` devDependency; no new dependency). Serve the built app with `pnpm preview --host 127.0.0.1 --port 4174 --strictPort`; the script routes `**/api/v1/**` with synthetic fixtures (modeled on `src/test/fakeBackend.ts`) and fails unexpected API calls.
- **Viewport matrix:** 360×640, 430×932, 1280×800, and 767/768 boundary (drawer open → resize to desktop → overlay/focus cleanup → shrink back starts closed).
- **Assertions per settled populated state:** `documentElement.scrollWidth <= clientWidth`, `main.scrollWidth <= main.clientWidth` when present, visible shell/dialog/drawer/toast/bell bounding boxes within viewport; wide table scrolls locally, last column/action reachable, `main` stationary; long values readable; representative inputs computed font-size ≥16px; interactive controls ≥44px; tall dialog actions reachable by internal scroll; published row/metric/heading present before measuring (no loading-state pass).
- **Coverage:** authenticated walk of all 11 pages and relevant sub-views (Unit inventory/reference, Actividades, Seguimientos, 4 Reportes tabs, login/password/TOTP, TEAMS and DEVOL states, long/large data, with/without search permission, long org name, platform admin vs org admin vs restricted permissions).
- **Desktop preservation:** 1280px comparison of shell, login split and representative populated pages against baseline screenshots/bounding boxes captured from an isolated checkout of `6891fce`; verify 256px sidebar, 64px single-row header, 24px main padding, Ctrl/Cmd+K, labels, table proportions, dialog widths, and absence of mobile trigger/backdrop.
- **Known flakes:** `App.test`/`LoginPage` timing under CPU load; run suites sequentially; preserve initial result, rerun affected files alone without competing load.
- **Optional:** Playwright WebKit requires downloading browser binaries — owner approval (Q5); manual device check may supply iOS-specific evidence.

## 12. Risks and open decisions
See `proposal.md` §5 (risks) and §6 (owner decisions D1–D10, Q1–Q5). Owner checkpoint AB is required before any implementation task (T04+) is dispatched.
