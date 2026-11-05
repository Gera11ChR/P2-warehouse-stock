# DMS-TELECOM (Project P2): System Architecture & Engineering Governance Constitution

**Version:** 2.0 — Ratified by the project owner on 2026-11-03 (see Ratification Record below)  
**Product:** DMS-TELECOM WMS PRO — Enterprise Fiber Optic Logistics, Inventory, Unit Operations & Administration  
**Governance methodology:** Specification-Driven Development (SDD) with OpenSpec  
**Scope:** Production system, migration from the current application, and promotion of approved capabilities demonstrated in `DMS_TELECOM_DEMO_VISUAL_OPCION_C`  
**Status rule:** This document became binding upon the owner ratification recorded below. Any further amendment requires the procedure in §13.

**Ratification Record (§13.4):**

- **Accepted version:** 2.0 (text unchanged by the act of ratification; only this header was updated).
- **Ratified by:** project owner, explicit written decision B-001/C1, dated 2026-11-03.
- **Designated reviewers:** project owner (sole approving authority). No subagent review is recorded and none is implied.
- **Effective change set:** this document in the working tree on branch `main` (base commit `c9b74ae`); at the time of ratification the file is uncommitted and no commit identifier exists yet.
- **Affected canonical specifications:** `openspec/openspec.yaml` rule `actor_header` (an unauthenticated `X-Actor` is recorded there as a known deviation from §3.1/§3.3; S01 must resolve it); `openspec/specs/001_core_logistics`, `002_stock_transfer` and `003_inventory_dashboard` are to be reviewed by the S01 change for tenant-scope impact.
- **Migrations required:** none are authorized by ratification. Implementation of §3.4 is governed by Season S01 and requires its own approval checkpoints (`docs/Seasons.md` §10.2).
- **Evidence:** owner decision B-001/C1, recorded in `docs/seasontasks.md` (decision D-001) and in `openspec/changes/2026-11-s01-identidad-tenant-rbac/proposal.md`.
- **Known drift acknowledged at ratification (not resolved here):** §6.2 (direct Consumo closure without a mandatory seguimiento) differs from current behavior and specs; it is assigned to Season S03. The numbering of §6 and §11 is non-contiguous (no §6.1, §6.6 or §11.1); this is recorded as an editorial observation only.

## Preamble

This Constitution establishes the non-negotiable governance framework, domain invariants, security boundaries, quality gates, and system-wide engineering principles for **DMS-TELECOM (Project P2)**. The product manages **Sección General**, **Inventario FO**, independent **Inventario por Unidad**, **Transferencias**, **Consumo**, **Actividades**, **Reportes**, **Auditoría**, and the proposed administration capabilities **Métricas** and **Configuración → Usuarios / Permisos / Gestión de catálogo**.

`Design Observation 2.txt` & `Structure.txt` are the **change-intent source**; and `DMS_TELECOM_DEMO_VISUAL_OPCION_C.html` is a **visual and interaction reference**, not proof of secure or complete production implementation. Their requirements MUST be reconciled through approved OpenSpec artifacts. The prototype SHALL NOT override existing domain behavior, transaction rules, or security guarantees merely because an interaction is visible in HTML.

This Constitution governs **what must always remain true**. Detailed workflows, field names, report templates, navigation, calculations, schemas, infrastructure, and technology choices MUST be specified and verified in subordinate artifacts. Human developers and AI sub-agents are equally bound by this Constitution.

---

## 1. Specification Supremacy & SDD Governance

**1.1 — Traceable Change Mandate.** No behavior-changing code, database schema change, permission adjustment, report mapping, or interface modification SHALL be implemented without an approved OpenSpec change set containing, at minimum, `proposal.md`, applicable requirement/design `spec.md` artifacts, and `tasks.md`. Where project conventions require EARS files or acceptance evidence, they SHALL be included.

**1.2 — Requirements/Design Separation.** Requirement Specifications SHALL define observable domain behavior and acceptance criteria; Design Specifications SHALL define the architecture and mechanisms realizing that behavior. UI mockups, code snippets, implementation decisions, and engineering assumptions SHALL NOT be silently promoted to domain requirements.

**1.3 — Canonical Source of Truth.** Authority descends from: **(1) Constitution → (2) canonical OpenSpec requirements, interpreted with their formally approved active deltas → (3) subordinate architecture/design specifications → (4) implementation code → (5) verification evidence → (6) illustrative prototypes**. Any conflicting or incomplete delta MUST be resolved through governance rather than discretionary implementation.

**1.4 — EARS Syntax.** Every functional requirement SHALL use formal EARS syntax: Ubiquitous, Event-Driven, State-Driven, Option-Driven, or Unwanted Behavior. Ambiguous narrative cannot serve as an executable acceptance contract.

**1.5 — Immutable Requirement IDs.** Every functional and non-functional requirement MUST carry a unique, immutable identifier following `[REQ-<DOMAIN>-<NUMBER>]`, for example `[REQ-TENANT-001]` or `[REQ-CONSUME-001]`. Retired identifiers SHALL NOT be reassigned.

**1.6 — Current-State Preservation.** Capabilities explicitly marked unchanged in approved change scope SHALL retain their behavior, interfaces, records, and applicable acceptance tests except where a separately approved change states otherwise. A visual redesign does not imply authority to rewrite core inventory logic.

**1.7 — Implementation Status Truthfulness.** Each capability SHALL be classified as existing, proposed, simulated, partially implemented, or production-verified. Screenshots, prototype demonstrations, and passing frontend interactions alone SHALL NOT be represented as evidence of production functionality.

**1.8 — Agent Scope and Phase Discipline.** Sub-agents SHALL work only within approved tasks, their defined authority, and the project's canonical nine-phase SDD lifecycle. They SHALL raise unresolved requirements or architecture conflicts instead of inventing business rules or bypassing review gates.

---

## 2. Core Domain Invariants & Data Integrity

**2.1 — Non-Negative Stock.** Every material balance in **Sección General**, **Inventario FO**, and each **Unidad** SHALL remain non-negative. No interface, API, job, import, direct database write, or concurrent action may circumvent this invariant. Any proposed exception requires a formal constitutional amendment.

**2.2 — Independent Inventory Contexts.** General, FO, and each Unit SHALL maintain distinct, identifiable inventory balances. A material may legitimately exist in multiple inventories as separate quantities. Individually tracked physical assets, where applicable, SHALL have one valid location or explicit controlled in-transit status at a time.

**2.3 — Stable Material Identity.** Material references SHALL have stable identities independent of presentation order or inventory-local settings. List position and `ID LISTA` SHALL NOT be treated as operational identity. Warehouse- or Unit-specific minimum stock, category, and unit-of-measure configuration SHALL NOT silently mutate other inventories' settings or historical transaction facts.

**2.4 — Controlled Balance Mutation.** Stock SHALL change only through approved, attributable operations such as a confirmed transfer, return, consumption closure, initial load, or auditable adjustment. Editing a material's description, minimum, price, category, or measurement metadata SHALL NOT directly rewrite its stock. Existing architectural specifications governing PostgreSQL transaction functions and database write boundaries remain applicable unless formally revised.

**2.5 — Serializable State Transitions.** Concurrent operations SHALL prevent race conditions, lost updates, duplicate allocations, and overspending of available stock through appropriate locking/isolation and validated transaction boundaries.

**2.6 — Immutable Ledger & Counter-Adjustments.** Confirmed inventory movements, consumption closures, and security/operational audit evidence SHALL be append-only as historical facts. Corrections SHALL use authorized, auditable counter-transactions or compensating events linked to the original operation, never silent mutation or deletion.

**2.7 — Units, Quantity Precision & Monetary Integrity.** Quantity precision and allowed increments SHALL be validated against the associated unit of measure; conversions SHALL be explicit and approved. Monetary calculations SHALL use deterministic decimal arithmetic, a defined currency and rounding policy, and preserved historical valuation evidence where a transaction/report requires it.

---

## 3. Tenant Isolation, Organization Scope & Identity

**3.1 — Tenant as a Mandatory Boundary.** Every operational object—material inventory, Unit, user assignment, transaction, consumption folio, activity, report, metric, and audit event—SHALL resolve to an authorized tenant context. Cross-tenant access or data modification SHALL be denied by default.

**3.2 — Organization Switching Is Not Authorization.** The organization selector SHALL expose only tenants to which the authenticated user is explicitly entitled. Switching the selected organization SHALL re-establish tenant-scoped authorization; it SHALL NOT transfer, merge, or reveal records belonging to another tenant.

**3.3 — Organization Hierarchy Explicitness.** Tenant, legal organization, branch, subsidiary, zone, and Unit are not interchangeable authorization scopes. Their relationships and inheritance rules SHALL be defined in canonical specifications rather than inferred from dropdown labels or demonstration data.

**3.4 — Mandatory Central Control Database and Database-per-Tenant Isolation.** DMS-TELECOM SHALL use a hybrid multi-tenant architecture comprising **one centralized PostgreSQL control database** for identities, user accounts, organizations, tenant memberships, roles, permissions, and tenant-to-database routing metadata, and **one independent PostgreSQL operational database for each tenant organization** for its inventory, Units, transfers, consumption folios, activities, operational reports, and tenant-scoped audit records. Different tenant organizations SHALL NOT share operational tables or use only `tenant_id` filtering or separate schemas within a shared operational database as a substitute for independent databases. The backend SHALL authenticate the principal, verify tenant membership and resource-scoped authorization, and select the tenant database through trusted server-side routing; client-supplied connection strings, database names, or credentials SHALL NOT control routing. Tenant database credentials and access privileges SHALL be isolated according to least privilege. Independent tenant databases MAY run within the same PostgreSQL instance or physical server; separate servers are NOT mandatory. Tenant provisioning, schema migrations, backups, recovery, and cross-tenant administrative operations SHALL be explicitly specified, controlled, and auditable. Cross-tenant operational access SHALL be denied by default.

**3.5 — Tenant-Aware Identity and Uniqueness.** Identifiers and uniqueness constraints SHALL be designed against the correct tenant and business scope. A folio, SKU, or username that appears identical in two authorized contexts SHALL NOT result in ambiguous lookup or record leakage.

---

## 4. Cybersecurity, Zero Trust & Access Control

**4.1 — Default Deny.** All API endpoints, internal service boundaries, background jobs, report downloads, and privileged commands MUST enforce server-side authentication and authorization. UI hiding, disabled buttons, or a JavaScript permission matrix are never sufficient controls.

**4.2 — Role, Action & Resource Scope.** Authorization SHALL consider the authenticated principal, tenant, specific operation (including **Ver, Crear, Editar, Eliminar** and domain-specific actions), and resource scope (assigned Unit, warehouse, and/or zone). Permissions SHALL apply consistently to read, write, export, and search operations. A UI permission labeled **Eliminar** SHALL NOT authorize physical deletion of immutable ledger, movement, or audit records.

**4.3 — Administrative Access Segregation.** **Administrador**, **Supervisor**, and **Técnico** are distinct business roles. A tenant administrator's broad powers SHALL NOT imply platform-wide access to other tenants. Supervisor geographic scopes and Técnico Unit assignments SHALL be enforced independently of visual navigation.

**4.4 — Protected Privileged Operations.** Administrative access elevation, permission changes, user management, tenant configuration, and other designated high-risk operations SHALL require verified MFA at the privilege boundary, with documented step-up/re-authentication policies.

**4.5 — Account Lifecycle.** Creation, editing, assignment, activation, deactivation, role changes, and session revocation SHALL be authorized and auditable. Deactivated users SHALL lose effective access according to the approved revocation policy; stale permissions SHALL NOT remain usable.

**4.6 — Secret Isolation.** Passwords, tokens, credentials, keys, and certificates SHALL NOT be hardcoded or stored as plaintext in source repositories, browser-persistent application data, or static deployment files. Secrets SHALL be managed through approved runtime secret mechanisms.

**4.7 — Session & Credential Security.** Production credentials SHALL be protected by approved adaptive password hashing and secure transport. Session issuance, expiry, renewal, logout, and any "Mantener sesión iniciada" behavior SHALL be server-authoritative and resistant to session fixation and unauthorized replay.

**4.8 — Payload, Search & Export Security.** All input SHALL undergo schema validation, allowlisted binding, and contextual encoding. Query filters, imported cells, descriptive text, and spreadsheet exports SHALL resist injection and unauthorized disclosure.

**4.9 — Demo Credential Non-Equivalence.** Quick profile switching, sample accounts, locally stored passwords, simulated MFA labels, and client-only sessions MAY exist only in explicitly isolated demonstrations. They SHALL NOT be accepted as production authentication or compliance evidence.

---

## 5. Reliability, Atomicity, Idempotency & Recoverability

**5.1 — Atomic Multi-Inventory Operations.** Any confirmed **TRANSF** or **DEVOL** that decreases one balance and increases another SHALL complete as one atomic transaction. No partial destination credit, origin debit, or orphan movement record is permitted.

**5.2 — Atomic Consumption Closure.** Closing a Unit consumption SHALL validate all material lines and available quantities, apply stock deductions, assign its folio, and persist immutable movement/consumption evidence as one consistent business operation.

**5.3 — Idempotent Commands.** Confirmations, imports, closures, and asynchronous report-generation commands SHALL use explicit replay protection or idempotency semantics. Retries MUST NOT duplicate stock movements, folios, activities, or reports.

**5.4 — Crash Safety & Post-Commit Work.** A failure during batch processing SHALL leave business data consistent. Document rendering, notifications, and other post-commit effects SHALL be recoverable and traceable without reapplying a completed stock transaction.

**5.5 — All-or-Nothing Validation.** Bulk movements and imports SHALL be fully validated before commitment. On failure the affected atomic batch SHALL be rejected without partial persistence, with actionable row/field error coordinates.

---

## 6. Unit Operations: Transferencias, Consumo & Actividades


**6.2 — Direct Consumption Workflow.** The target **Consumo** workflow SHALL support selecting available Unit materials and quantities and then **closing consumption directly**. Creating a separate preliminary "seguimiento" SHALL NOT be introduced as a required business step unless a new change explicitly restores it.

**6.3 — Consumption Constraints and Folios.** Every consumption line SHALL reference a material present in the authorized Unit, with a strictly positive, valid quantity not exceeding available stock. A successful closure SHALL produce a stable, uniquely resolvable, Unit-bound folio and an auditable closed record.

**6.4 — Activity/Consumption Association.** When consumed materials are displayed or attached to an **Actividad**, the **FOLIO** selector SHALL retrieve only consumption records belonging to the same authorized Unit and tenant. Selecting a folio SHALL retrieve the corresponding historical lines, quantities, units, and applicable valuation snapshots.

**6.5 — Accurate Activity Attribution.** Activity records SHALL be attributable to their authorized Unit, author, date/time, and specified requestor(s). The user-facing field **SOLICITANTE(S)** SHALL carry the requestor meaning rather than the previous customer-name label.


**6.7 — Movement Notification Semantics.** A confirmed transfer notification SHALL identify its authorized destination Unit and the existence of a confirmed movement without exposing the detailed materials list in the notification preview, unless a later approved requirement changes that policy.

---

## 7. Stock Health, Notifications & Operational Metrics

**7.1 — One Authoritative Stock Threshold Function.** Stock health SHALL be evaluated for each material-inventory record against its applicable minimum stock `M` and current balance `S`: **Rojo/Crítico** if `S <= M`; **Amarillo/Bajo** if `M < S <= 1.25 × M`; and **Verde/Óptimo** if `S > 1.25 × M`. Boundary values and zero-minimum behavior SHALL be covered by acceptance tests.

**7.2 — Consistent Stock Indicators.** All dashboards, tables, filters, metrics, and notification producers SHALL apply the same approved stock-health calculation and the correct inventory-local minimum. Presentation color alone SHALL NOT serve as a business-state source.

**7.3 — Scoped Critical Notifications.** The notification center SHALL show only critical stock alerts and permitted movement notices accessible to the active tenant/user scope. A critical alert SHALL identify its origin—General, FO, or the specific Unit—and summarize the affected material.

**7.4 — Notification Lifecycle vs. Domain Evidence.** Notifications are disposable presentation records, not inventory or audit records. An authorized user MAY remove a read notice; stock alerts SHALL cease to be active when the relevant stock moves out of red; and transient notice instances SHALL follow the specified **24-hour expiry** policy. Expiry or dismissal SHALL NEVER suppress the accurate display of an unresolved critical stock condition or delete transaction/audit evidence. De-duplication and reappearance rules SHALL be specified and tested.

**7.5 — Stock Health Distribution Scope.** The primary stock-health distribution chart SHALL calculate its **Óptimo / Bajo / Crítico** percentages using material-inventory records from **Sección General and Inventario FO**, as requested. It SHALL NOT silently include Units or change denominators. Any additional Unit view MUST be explicitly labeled and scoped.

**7.6 — Deterministic Days of Coverage.** The formula SHALL be `Días de cobertura = Existencia actual / Consumo promedio diario`, where `Consumo promedio diario = salidas históricas válidas / días analizados`. The standard period SHALL be **30 days for General and FO** and **7 days for each individual Unit**, without pooling distinct Units or double-counting transfers and final consumption.

**7.7 — Missing and Zero-Demand Data.** Coverage metrics SHALL disclose the measurement window and source events. When historical data are insufficient or average daily consumption is zero, the UI SHALL show an explicit **not calculable / no recorded demand** state rather than fabricated finite days. Demonstration estimates SHALL remain clearly labeled as illustrative.

**7.8 — Financial Metric Integrity.** **Valor del Inventario por Categoría** SHALL aggregate valid `stock × valor unitario` amounts in MXN across the explicitly identified inventory scope, with category subtotals and shares derived from the same total. A combined valuation SHALL prevent accidental double counting of the same movement as inventory value and SHALL disclose scope and valuation assumptions.

---

## 8. Reports, Folios & Official Spreadsheet Contracts

**8.1 — Official Report Fidelity.** Production reports SHALL honor the organization-approved `.xlsx` templates, relevant headers, numeric formats, dates, material identifiers, quantities, units of measure, and required signatures/sections. A visual HTML table or a CSV export is not a substitute for an official XLSX deliverable.

**8.2 — Targeted Column Mapping.** For the reports **`1 ACTA DE REPORTE NORMAL`** and **`2 ACTA DE REPORTE EXTENSO`**, the approved column mapping SHALL be **`CANT. | U.M. | DESCRIPCION`** instead of `CANT. | DESCRIPCION | U.M.`. The changed mapping SHALL apply only to the designated templates and SHALL be verified against the actual template cells.


**8.4 — Consumption and Activity Reports.** Closing a consumption SHALL trigger its report workflow after successful closure, preserving the established reporting intent. Activity reports SHALL maintain a verifiable association with the selected consumption folio when consumed materials are reported.

**8.5 — Unit Price Versus Calculated Total.** For each applicable report line, the numeric relation SHALL be `Valor total = Valor unitario × Cantidad`. **Valor unitario** and **Valor total** are distinct business concepts and MUST NOT be silently conflated, even if a supplied spreadsheet label is inconsistent. The exact template-cell mapping for the field described in `Design Observation 2.txt` as **"VALOR UNITARIO"** SHALL be approved in the subordinate report specification before implementation.

**8.6 — Reproducible Report Evidence.** Generated reports SHALL use authoritative, tenant-scoped records and historical transaction values where applicable. The generating actor, source folio, template version, report status, and regeneration/retry history SHALL remain traceable.

**8.7 — Export Authorization.** Report listing, searching, filtering, download, and regeneration SHALL enforce the same tenant, Unit, and action-level authorization as the underlying records; possession of a folio alone is not authorization.

---

## 9. API Governance, Bulk Ergonomics & Contract Stability

**9.1 — Versioned API Contracts.** Public and internal application interfaces SHALL have explicitly documented, validated, versioned contracts, deterministic failures, strict property typing, and stable transaction semantics.

**9.2 — Backend as Decision Authority.** Stock validation, role checks, tenant resolution, folio creation, calculation rules, and report-data preparation SHALL be enforced by trusted backend/database boundaries—not entrusted solely to frontend JavaScript or demo state.

**9.3 — Bulk Staging and Pre-Commit Review.** High-volume inventory operations SHALL support staged selection, visibility into affected sources/destinations, quantity checks, and pre-commit validation with exact failure information.

**9.4 — Compatibility and Migration.** A change to names, API payloads, material references, or report format SHALL include documented compatibility handling and a tested migration path. Existing records SHALL NOT be discarded merely to match a new prototype's in-memory schema.

---

## 10. Observability, Auditability & Operational Evidence

**10.1 — Structured Telemetry.** Application and transaction lifecycles SHALL emit structured, machine-readable diagnostic events with stable correlation/trace identifiers, without exposing secrets or unnecessary personal data.

**10.2 — Immutable Audit Coverage.** Authentication, MFA and access-elevation events, denied sensitive actions, role/permission changes, tenant switches where relevant, inventory modifications, transfer/consumption confirmations, and report generation SHALL be audit-visible with actor, tenant, affected resources, timestamp, result, and correlation context.

**10.3 — Separation of Alerts and Audit Trail.** Clearing a UI notification or dismissing a status badge SHALL NOT erase evidence from the immutable audit ledger. Any retained notification records SHALL obey independently specified retention and access rules.

**10.4 — Failure Transparency.** Failed background work, report exports, authorization denials, consistency exceptions, and metric-data gaps SHALL be observable and diagnosable without exposing protected data across users or tenants.

---

## 11. User Experience, Administrative Navigation & Demo Boundaries


**11.2 — Authorized Administration.** The proposed **Configuración** area SHALL group **Usuarios**, **Permisos**, and relocated **Gestión de catálogo (Categorías y Unidades de Medida)**. **Métricas** SHALL remain an identifiable reporting/monitoring capability. Navigation visibility SHALL reflect—but never replace—server-enforced authorization.

**11.3 — Identity and Context Clarity.** The session interface SHALL identify the active organization and effective user/role. The notification bell SHALL expose only context-authorized notices. A login interface MAY display eligible organization selection and a persistent-session preference, but actual session/tenant validation MUST occur on the server.

**11.4 — Terminology and Localization.** Operator-facing navigation and field labels SHALL use the project's approved Spanish terminology, including **Inventario**, **Consumo**, **Actividades**, **SOLICITANTE(S)**, **FOLIO**, and applicable movement names. Engineering documentation MAY remain in English.

**11.5 — Prototype Is Not the Production Runtime.** Browser `localStorage`, `sessionStorage`, demo credentials, hard-coded coverage values, and prototype CSV export are demonstration mechanisms only. The authorized production build SHALL integrate the trusted backend and approved database/report infrastructure before any production capability is declared complete.

**11.6 — Accessible and Predictable Interaction.** Login, account configuration, alerts, inventory controls, transaction confirmation, and report downloads SHALL provide understandable labels, status feedback, focus behavior, and deterministic failure states appropriate to the user's role.

---

## 12. Quality Assurance, Evidence & Definition of Done

**12.1 — Requirement-to-Evidence Traceability.** Every `[REQ-<DOMAIN>-<NUMBER>]` SHALL map to documented verification evidence appropriate to the requirement: automated unit/integration/transaction tests, static checks, permission-boundary tests, report fixture comparisons, UI acceptance checks, or formal review.

**12.2 — Non-Negotiable Regression Coverage.** Tests SHALL verify negative-stock rejection, concurrent updates, atomic transfer/consumption behavior, idempotent confirmation, tenant isolation, Unit-scoped folio access, MFA/role authorization, audit immutability, notification lifecycle, threshold boundaries, metric scopes, and XLSX field fidelity.

**12.3 — Definition of Done.** A change SHALL NOT be merged, deployed, or archived as completed unless: **(a)** all mapped automated tests pass at **100%**; **(b)** required production builds pass with zero type errors and zero build warnings; **(c)** `openspec validate --specs --strict` or its formally approved equivalent completes with zero specification violations; **(d)** all applicable domain and security invariants remain verified; and **(e)** the approved acceptance evidence and migration notes are recorded.

**12.4 — Demo/Production Gate.** Visual resemblance to Option C is insufficient for acceptance. Every simulated feature promoted into the real application SHALL pass backend integration, authorization, persistence, security, and report-verification gates. No demo claim SHALL be used to waive those gates.

**12.5 — Backward-Compatible Acceptance.** All approved unchanged modules and previously valid business records SHALL pass regression acceptance unless a breaking change is expressly approved with a migration, data reconciliation, and rollback strategy.

---

## 13. Constitutional Governance & Amendments

**13.1 — Formal Amendment Only.** This Constitution MAY be amended only through an approved OpenSpec proposal recording rationale, impact on existing specifications, security and data implications, required migrations, and verification evidence.

**13.2 — Non-Bypassability.** No human developer, deployment operator, AI agent, interface prototype, or administration role is authorized to bypass constitutional controls without an approved constitutional amendment.

**13.3 — Unresolved Ambiguities Must Remain Visible.** A contradiction between the current application, observation text, prototype behavior, or existing specifications SHALL be recorded as an explicit design decision or open issue. It SHALL NOT be "resolved" by silently adopting the easiest implementation.

**13.4 — Controlled Ratification.** Approval SHALL record the accepted version, effective change set, affected canonical specs, migrations, and designated reviewers. Until ratification, this version remains a proposal and the previously approved Constitution stays in force.

---

## Informative Appendix A — Change-Scope Mapping (Not a Substitute for OpenSpec Requirements)

The following maps the three supplied references to the specification work that must accompany the amendment. This appendix is **informative**; its details must be translated into approved `[REQ-...]` entries and acceptance criteria.

| Source-informed scope | Required downstream specification work |
| --- | --- |
| Option C login, organization/user selectors | Authentication, eligible tenant selection, session persistence policy, password-visibility control, role/Unit/zone scopes, explicit demo-profile distinction, and separation of demo profiles from actual accounts. |
| General inventory header and calendar | Add the tenant selector, user/role selector, and notification bell in their requested positions; retain the calendar visual reference; do not import the prototype's unrelated "Generar reporte" control into this area. |
| Configuración → Usuarios / Permisos / Gestión de catálogo | Account lifecycle, role/action permissions (Ver/Crear/Editar/Eliminar), Unit assignments, catalog relocation and authorization. |
| Unit tab labels and direct Consumo closure | Use approved Spanish title case (including **Inventario**, **Consumo**, **Actividades**); no mandatory seguimiento-creation step; atomically close selected quantities, generate folio, and enqueue/report XLSX output after closure. |
| Actividades with FOLIO and SOLICITANTE(S) | Only authorized Unit folios; historical consumed materials; updated label and placeholder `Ej. Acelmo Hernández, Guillermina Juárez, Organización - Nombre`; linked activity/report data. |
| Stock alerts and bell | Red ≤100% minimum, amber >100% through 125%, green >125%; origin-aware notice, short transfer notice, dismissal, resolved-alert removal, 24-hour transient retention. |
| Métricas | General+FO stock-distribution population; General/FO coverage 30 days; each Unit coverage 7 days; inventory value by category in MXN from a defined scope. |
| Official report changes | XLSX fidelity, `CANT. | U.M. | DESCRIPCION` in the two named Acta templates, movement/consumption report triggers, unit-price-versus-total cell mapping. |
| Prototype implementation gaps | Replace client-side authentication and persistence, simulated MFA, fixed illustrative metrics, frontend-only authorization, and CSV export before production promotion. |

### Open issues requiring explicit approval in design specifications

1. **Spreadsheet label ambiguity:** The observation refers to a field labeled `VALOR UNITARIO` but asks it to contain `valor unitario × cantidad`, which mathematically denotes `VALOR TOTAL`. Approve the exact worksheet/cell label and mapping without corrupting either meaning.
2. **Notification expiry:** Specify whether the 24-hour rule expires each notification instance, when active critical conditions generate a renewed notice, and how users are kept aware of unresolved critical stock without notification spam.
3. **Analytics source events and scope:** Specify which outbound movements count toward historical consumption for each inventory type, the selected scope for category valuation, and how low/no-data conditions are rendered.
4. **Tenant organizational hierarchy:** Specify whether an organizational entry is a tenant, branch, or subsidiary and define permission inheritance without permitting unauthorized cross-tenant access.
5. **Existing feature parity:** Compare every existing screenshot workflow with the implementation acceptance matrix; Option C's absence of an existing feature SHALL NOT authorize its deletion.
