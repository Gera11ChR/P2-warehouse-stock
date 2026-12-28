---
name: frontend-workflow-quality
description: Implement and review P2 React/TypeScript workflows with complete async states, permissions, validation, accessibility, and safe transaction UX.
---

# Purpose
Deliver reliable operator-facing workflows while keeping business rules and authorization enforced by the backend/database.

## Use when
Implementing or reviewing forms, inventory tables, transfers, deployment consumption, reports, or role-dependent navigation.

## Procedure
1. Read `AGENTS.md`, approved OpenSpec acceptance criteria, existing UI conventions, and current API contracts.
2. Map the complete user journey, including empty, loading, success, validation, conflict, forbidden, expired-session, and server-error states.
3. Define form validation for usability while retaining authoritative backend validation.
4. Ensure explicit confirmation for consequential actions, disabled states during submission, and safe handling of retries or duplicate clicks.
5. Apply role-based visibility as UX only; verify API authorization remains server-side.
6. Preserve accessible labels, keyboard navigation, focus behavior, and meaningful status messages.
7. Use existing components and design conventions unless the task authorizes broader redesign.
8. Validate with focused frontend tests, type checks, and build checks as relevant; report actual results.
9. Update `MEMORY.md` at task completion as required by `AGENTS.md`.

## P2 rules
- **Double submit:** disable submission while pending and reuse the idempotency key the contract defines (`clave_idempotencia`). Never retry silently.
- **Data refresh:** after a successful mutation, invalidate through the helpers in `frontend/src/hooks/queryKeys.ts` and render what the server returns. Never patch the cache with client-calculated stock.
- **High-risk confirmations** (transfers, returns, adjustments, cancellations, imports, consumption closure): show operation, Unidad, material, quantity, origin, destination and estimated result. Label estimates as estimates; no generic "Are you sure?" prompts.
- **Stock sources:** keep General, Inventario FO and Unidad views visibly distinct; never present them as one source. Never change a unit of measure received from the backend.
- **Dialogs:** reuse `useDialogA11y` for focus and keyboard behavior.
- **Product name:** write it exactly as `DMS - TELECOM`.

## Guardrails
- Do not calculate or authorize inventory mutations exclusively in the browser.
- Do not fabricate API responses or assume endpoint fields that have not been verified.
- Do not hide failures behind success toasts or retry non-idempotent operations blindly.
- Avoid unrelated visual redesign or new dependencies without approval.

## Output
Workflow/state matrix; affected components; API assumptions verified; accessibility and permission checks; test evidence; pending approvals.
