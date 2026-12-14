# EARS Requirements — S05: Configuration Navigation & Catalog Relocation

**Change ID:** `2026-12-s05-configuracion-reubicacion-catalogo` · **Derived from:** `spec.md` v1.0 (2026-12-14). The sentences are copied word for word. If they differ from `spec.md`, `spec.md` prevails and this file is regenerated, never edited by hand.
**Totals:** 11 requirements and 12 scenarios: NAV 4/4, CAT 3/3, SEC 2/3, OPS 2/2. Patterns: event-driven 4, unwanted behavior 2, ubiquitous 5.

## NAV — navigation
| REQ | Pattern | EARS |
|---|---|---|
| REQ-NAV-001 | event-driven | WHEN the session holds `catalogo.admin`, THE SYSTEM SHALL show "Gestión de catálogo" in the `Configuración` group after `Usuarios` and `Permisos`, and selecting it SHALL render the existing catalog management panel with breadcrumb `Configuración / Gestión de catálogo`. |
| REQ-NAV-002 | unwanted | IF the session lacks `catalogo.admin`, THEN THE SYSTEM SHALL NOT show the entry and SHALL ignore any in-app navigation to page `catalogo`. |
| REQ-NAV-003 | ubiquitous | THE SYSTEM SHALL NOT render catalog management in `Sección General`. |
| REQ-NAV-004 | event-driven | WHEN a material form is opened, THE SYSTEM SHALL keep listing the active categories and U.M. from the existing read endpoints for every role that holds `catalogo.ver` and can open that form. |

## CAT — catalog preservation
| REQ | Pattern | EARS |
|---|---|---|
| REQ-CAT-001 | ubiquitous | THE SYSTEM SHALL reuse the existing `CatalogManagementPanel`, catalog hooks, services and `/api/v1/catalogo/*` endpoints unchanged, and SHALL introduce no second catalog component, hook, service, endpoint or migration. |
| REQ-CAT-002 | event-driven | WHEN a category or U.M. is renamed or soft-deleted, THE SYSTEM SHALL behave exactly as `spec.md` §4 describes, without cascading deletes and with existing material references kept. |
| REQ-CAT-003 | event-driven | WHEN a category or U.M. is renamed or soft-deleted, THE SYSTEM SHALL leave every stock balance (General, FO, each Unidad) and every movement row unchanged. |

## SEC — authorization and tenant
| REQ | Pattern | EARS |
|---|---|---|
| REQ-SEC-001 | unwanted | IF an actor without `catalogo.admin` calls a category/U.M. create, rename or delete endpoint directly, THEN THE SYSTEM SHALL answer 403 and change nothing, while the read endpoints keep requiring only `catalogo.ver`. |
| REQ-SEC-002 | ubiquitous | THE SYSTEM SHALL read and write categories and U.M. only in the operational DB of the session's tenant. |

## OPS — baseline and regression
| REQ | Pattern | EARS |
|---|---|---|
| REQ-OPS-001 | ubiquitous | THE SYSTEM SHALL introduce no migration, schema, backend `app/` or OpenAPI change: Alembic head stays `0033`, and `hashrelation/s01..s03/` stay byte-identical. |
| REQ-OPS-002 | ubiquitous | THE SYSTEM SHALL keep the backend, SQL and frontend suites, mypy, lint and build green against the pre-season baseline. |
