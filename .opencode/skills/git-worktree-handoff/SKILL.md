---
name: git-worktree-handoff
description: Prepare a verifiable P2 task handoff across Git worktrees, including changed and untracked files, tests, approval status, and MEMORY.md updates.
---

# Purpose
Provide a concise, factual handoff between P2 tasks, agents, or sessions without mixing worktrees or bypassing approval gates.

## Use when
Finishing a task, handing work to a reviewer, changing sessions, or preparing a commit proposal.

## Procedure
1. Verify the active repository root, branch, worktree path, HEAD, and `git status --short`.
2. Inspect tracked changes with `git diff --stat`, `git diff --check`, and scoped diffs.
3. Enumerate untracked files separately; `git diff` does not include them.
4. Classify changes as intended, unrelated, generated, sensitive, or requiring follow-up.
5. Summarize executed tests and checks, with exact outcomes; label older evidence as historical.
6. Record unresolved questions, pending approvals, and the next safe action.
7. Update `MEMORY.md` at task completion according to `AGENTS.md`, keeping current worktree status accurate and concise.
8. Produce a suggested commit message only when useful; request approval before committing, merging, pushing, deleting branches, or discarding changes.

## Guardrails
- Never assume multiple worktrees are isolated from shared services or databases.
- Do not overwrite another agent's work, force-push, reset, clean, or cherry-pick without authorization.
- Do not include credentials, personal data, or private secrets in handoff notes.
- Do not duplicate the entire contents of `MEMORY.md` in a separate persistent document.

## Output
Worktree/branch/HEAD; changed and untracked files; diff checks; test evidence; pending approvals; concise next-step handoff.
