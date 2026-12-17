# EARS Requirements — mobile-responsive: Mobile adaptation of the frontend (360px–430px)

**Change ID:** `mobile-responsive` · **Status:** DRAFT v1 (synthesized from T01/T02 audits, 2026-12-17) · **Derived from:** `spec.md` v1.
- Each sentence is copied word for word from the `### Requirement:` statement in `spec.md`, without decision tags.
- If this file differs from `spec.md`, `spec.md` prevails and this file is regenerated, never edited by hand.

**Totals:** 10 requirements and 18 scenarios: DET 1/2, NAV 1/3, HDR 1/1, OVF 1/2, TBL 1/3, FRM 1/2, DIA 1/2, DTP 1/1, OPS 2/2.

## DET — mobile detection
| REQ | Pattern | EARS |
|---|---|---|
| REQ-DET-001 | ubiquitous | THE SYSTEM SHALL expose a single shared frontend hook `useIsMobile(): boolean` aligned with Tailwind's `md` breakpoint (`48rem` = 768px), returning `true` below 768px, `false` when `window.matchMedia` is unavailable (including jsdom's default), subscribing to media-query changes with cleanup on unmount, and never branching on viewport width anywhere else in the frontend. |

## NAV — mobile navigation
| REQ | Pattern | EARS |
|---|---|---|
| REQ-NAV-001 | state-driven | BELOW the `md` breakpoint, THE SYSTEM SHALL replace the permanent icon rail with an off-canvas navigation drawer opened from a header control and, AT `md` and above, SHALL render the existing permanent sidebar unchanged. While open on mobile the drawer SHALL trap focus, close on Escape, backdrop click and navigation, restore focus to the trigger, and expose `aria-expanded`/`aria-controls` on the trigger; the sidebar SHALL remain a single `<aside>` with a single `<nav aria-label="Navegación principal">` and no duplicate navigation DOM. |

## HDR — mobile header
| REQ | Pattern | EARS |
|---|---|---|
| REQ-HDR-001 | state-driven | AT a mobile viewport, THE SYSTEM SHALL render the header so that the menu trigger, organization context, breadcrumb, search (when permitted), notification bell and logout control are all visible and operable without clipping or page overflow, using a wrapped two-row layout on mobile; AT `md` and above the header SHALL render as today (single row, `h-16`, existing search hint and labels). |

## OVF — horizontal overflow
| REQ | Pattern | EARS |
|---|---|---|
| REQ-OVF-001 | ubiquitous | AT a mobile viewport (360px and 430px), THE SYSTEM SHALL render every reachable page with no `main` horizontal overflow and no visible shell, dialog, drawer, notification panel or toast clipped by the viewport; the same assertions SHALL hold with populated long data (long codes, descriptions, amounts). |

## TBL — tables
| REQ | Pattern | EARS |
|---|---|---|
| REQ-TBL-001 | ubiquitous | AT a mobile viewport, THE SYSTEM SHALL render data tables so their content is reachable without `main` horizontal overflow: every table SHALL be contained in a local `relative overflow-x-auto` region, and the five operator tables (`InventoryTable`, `FibraOptica`, `EquipoInventoryTable`, `Transferencias` available stock, `Transferencias` history) SHALL present a mobile card list (`<ul>` + `<dl>`, row selection and actions as real buttons with >=44px targets) rendered instead of the table when mobile is detected; desktop (and jsdom's default desktop) SHALL keep the exact existing `<table>` DOM. |

## FRM — forms and touch targets
| REQ | Pattern | EARS |
|---|---|---|
| REQ-FRM-001 | ubiquitous | AT a mobile viewport, THE SYSTEM SHALL render every form input, select and textarea's text at >=16px and interactive tap targets at >=44px in their smaller dimension (via a shared mobile-only style rule/utility), without changing desktop computed styles. |

## DIA — dialogs and overlays
| REQ | Pattern | EARS |
|---|---|---|
| REQ-DIA-001 | ubiquitous | AT a mobile viewport, THE SYSTEM SHALL render dialogs/modals/drawers with viewport gutters, a `dvh`-bounded panel that scrolls internally with reachable action buttons, and widths that never exceed the viewport; the material detail drawer and notification bell panel SHALL fit within 360px with no left/right clipping, and toasts SHALL be inset with wrapping text. |

## DTP — desktop preservation
| REQ | Pattern | EARS |
|---|---|---|
| REQ-DTP-001 | state-driven | AT a desktop viewport (>=768px), THE SYSTEM SHALL preserve the existing layout, navigation, dialogs, tables and behavior, with mobile-only changes expressed as `max-md:`/mobile-scoped additions and the existing test suite passing without assertion edits. |

## OPS — operations and verification
| REQ | Pattern | EARS |
|---|---|---|
| REQ-OPS-001 | ubiquitous | THE SYSTEM SHALL change only `frontend/` source, styles and tests; SHALL add no dependency and edit no lockfile, `package.json`, `pyproject.toml`, backend file or `hashrelation/` snapshot; and SHALL keep all UI text Spanish and technical identifiers unchanged. |
| REQ-OPS-002 | ubiquitous | THE SYSTEM SHALL pass frontend lint (`pnpm lint`), production build (`pnpm build`) and frontend tests (`pnpm test` plus targeted Vitest runs) with no new failure, and SHALL provide a reproducible viewport check (existing Playwright devDependency; Chromium) covering 360×640, 430×932, 1280×800 and the 767/768 boundary (overflow on `main`, element bounds, 16px/44px computed checks, desktop preservation), recording its evidence. |
