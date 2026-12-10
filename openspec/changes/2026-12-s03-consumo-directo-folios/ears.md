# EARS Requirements — S03: Direct Unit Consumption, Folios & Activities

**Change ID:** `2026-12-s03-consumo-directo-folios` · **Derived from:** `spec.md` v1.0 (2026-12-08). The sentences are copied verbatim; if they differ from `spec.md`, `spec.md` prevails and this file is regenerated.
**Totals:** 28 requirements and 47 scenarios: CDIR 8/14, FOLIO 5/9, ACTV 3/5, CSEC 2/4, CUI 5/9, COPS 5/6. Patterns: event-driven 17, ubiquitous 8, state-driven 2, unwanted behavior 1.

## CDIR — direct consumption
| REQ | EARS |
|---|---|
| REQ-CDIR-001 | WHEN an authorized user confirms "Cerrar consumo" for a Unit, THE SYSTEM SHALL register a closed consumption in one transaction without creating an `ABIERTA` record. |
| REQ-CDIR-002 | WHEN a closure is submitted, THE SYSTEM SHALL reject the whole request unless the Unit is active, there is at least one line, every material is active and appears once, and every quantity is > 0 with at most 3 decimals. |
| REQ-CDIR-003 | WHEN a closure is confirmed, THE SYSTEM SHALL check every line against the locked Unit balance and either decrement every line exactly once or persist nothing. |
| REQ-CDIR-004 | WHILE closures for the same Unit run concurrently, THE SYSTEM SHALL never let their combined consumption exceed the stock or drive a balance negative. |
| REQ-CDIR-005 | WHEN a direct closure is submitted, THE SYSTEM SHALL require an idempotency key and return the original result, without a second consumption, for a repeat of that key by the same actor. |
| REQ-CDIR-006 | WHEN a closure commits, THE SYSTEM SHALL write one audit event per line and one CONSUMO acta snapshot in the same transaction. |
| REQ-CDIR-007 | WHILE a Unit has an `ABIERTA` record created before S03, THE SYSTEM SHALL allow it to be closed through the existing close route, issuing a folio, and SHALL offer no way to create new `ABIERTA` records. |
| REQ-CDIR-008 | THE SYSTEM SHALL provide no operation that reopens, cancels, edits or deletes a closed consumption or its folio. |

## FOLIO
| REQ | EARS |
|---|---|
| REQ-FOLIO-001 | WHEN a closure commits, THE SYSTEM SHALL assign it exactly one folio `C-` + number (at least 4 digits, never truncated), unique within the tenant and consecutive among committed closures. |
| REQ-FOLIO-002 | WHEN a folio is issued, THE SYSTEM SHALL store, append-only, its Unit, closure, acta, closure time and stored lines, including `valor_unitario` frozen at closure. |
| REQ-FOLIO-003 | WHEN migration `0033` runs, THE SYSTEM SHALL issue one folio to every existing `CERRADA` record in (`closed_at`, `id`) order, with a null `valor_unitario`, and leave `R` folios, actas and activities unchanged. |
| REQ-FOLIO-004 | WHEN a direct closure commits, THE SYSTEM SHALL return its `folio`, `folio_num`, `acta_id`, closure id, closure time and stored lines. |
| REQ-FOLIO-005 | WHEN an authorized user reads a Unit's folios, THE SYSTEM SHALL list that Unit's folios newest first, each with its local date and linked activity `R` folio or none, and SHALL return a folio's stored lines rather than current stock. |

## ACTV — activities
| REQ | EARS |
|---|---|
| REQ-ACTV-001 | WHEN an activity is confirmed, THE SYSTEM SHALL require a folio of the same Unit that has no activity yet. |
| REQ-ACTV-002 | WHEN an activity is confirmed, THE SYSTEM SHALL copy each line's `valor_unitario` from the folio, and SHALL use the catalog value at confirmation only when the folio's value is null (backfilled folios). |
| REQ-ACTV-003 | THE SYSTEM SHALL keep the existing activity fields, `R` folio numbering, history and activity XLSX report unchanged. |

## CSEC — authorization and scoping
| REQ | EARS |
|---|---|
| REQ-CSEC-001 | WHEN a consumption, activity or folio operation is requested, THE SYSTEM SHALL require Unit membership (organization admin exempt) plus `consumo.operar` to close, `actividades.crear` to register and `actividades.ver` to read folios, with the role matrix unchanged and no new MFA step-up. |
| REQ-CSEC-002 | IF a request names a folio or closure outside the caller's authorized Unit or tenant, THEN THE SYSTEM SHALL deny it without revealing that it exists. |

## CUI — operator interface
| REQ | EARS |
|---|---|
| REQ-CUI-001 | THE SYSTEM SHALL label the Unit tabs **Inventario**, **Configuración**, **Consumo** and **Actividades**. |
| REQ-CUI-002 | WHEN the user opens Consumo, THE SYSTEM SHALL offer the existing positive-stock material selector with add/edit/remove lines, and a confirmed **Cerrar consumo** action instead of "Crear Seguimiento". "Agregar todo" adds the missing materials with blank quantities. |
| REQ-CUI-003 | WHEN a closure succeeds, THE SYSTEM SHALL show its folio and an **Exportar acta** button that exports that acta. An export failure shows an error, stays retryable and changes no stock. |
| REQ-CUI-004 | THE SYSTEM SHALL label the activity requester field **SOLICITANTE(S)** with the placeholder `Ej. Acelmo Hernández, Guillermina Juárez, Organización - Nombre`. |
| REQ-CUI-005 | WHEN Actividades opens for a Unit, THE SYSTEM SHALL show a **FOLIO** select at the upper right of MATERIALES CONSUMIDOS. It lists only that Unit's folios from the API, defaults to the newest pending one, and shows the selected folio's stored lines. A folio that already has an activity is shown read-only with its `R` folio. |

## COPS — operations and contract
| REQ | EARS |
|---|---|
| REQ-COPS-001 | THE SYSTEM SHALL produce the consumption XLSX only from a committed acta, on demand and repeatably, and SHALL never change stock or consumption when an export fails or repeats. |
| REQ-COPS-002 | THE SYSTEM SHALL derive every business date of S03 closures, folios and consumption reports (record date, folio date, report filters and document date) in `P2_REPORTES_TZ`. |
| REQ-COPS-003 | WHEN migration `0033` is applied to a tenant database at `0032`, THE SYSTEM SHALL create the S03 objects and backfill in that database only, and SHALL deny tenants not at `0033` (fail-closed). |
| REQ-COPS-004 | THE SYSTEM SHALL freeze the S03 OpenAPI contract under `hashrelation/s03/` after the owner approves its exact diff, leaving `hashrelation/s01/` and `s02/` byte-identical. |
| REQ-COPS-005 | THE SYSTEM SHALL keep the existing inventory, transfer (`TEAMS`/`DEVOL`), audit, S01 and S02 suites green. |
