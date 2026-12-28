# MEMORY.md — P2 / DMS-TELECOM

Live state, decisions and pitfalls. Rules: `AGENTS.md`. Older logs: [`docs/archive/memory-history-2026-12.md`](docs/archive/memory-history-2026-12.md).

## Current state (verified 2026-12-28)
- Seasons S01–S06 are complete and archived. No OpenSpec change is active.
- `saas-security-hardening`: promoted 2026-12-16 (`a7c34e5`); T10 rolled out the same day.
- `mobile-responsive`: merged 2026-12-17 (`0e73648`).
- `metrics-unit-stock-donut`: promoted 2026-12-21 (`cdf0507`).
- Migration heads expected by the code: tenant `0033`, control `0002`.
- `main` and `P2-Implementations` are synced and pushed to `origin` as of 2026-12-28.
  Docs alignment was promoted at `e619b62`. Pushes still require owner approval.
- Codex CLI `0.180.0` (updated 2026-12-23).

## Runtime
- Official: HTTPS `:8443` through `~/p2-local/launch_lan.sh`, serving `/home/gerar/P2` and its `frontend/dist`.
- It was stopped on 2026-12-28, as was `:8000`. Start it with the wrapper, which syncs origins and the leaf to the `eth1` IP.
- `lan.json` origins: `127.0.0.1`, `localhost`, `192.168.1.133` (all `:8443`). `eth1` is now `192.168.18.61`; the next launch updates this.
- Leaf SAN: `127.0.0.1`, `localhost`, `192.168.1.133`, `192.168.30.209`, `192.168.18.61`; expires 2029-03-27.
- CA sha256 `98:90:67:83…33:F3:E7`, expires 2036-12-12. Never use `--force-ca`: phones trust this CA.
- PostgreSQL listens on `127.0.0.1:5432` only.
- `:8000` (`start_backend.py`) is a loopback fallback for local development.

## Frozen OpenAPI contracts
- `hashrelation/`: `s01/t25`, `s02/t09`, `s03/t05`, `s06/t01`, `mud/t03`; checked by `backend/tests/test_openapi_contract*.py`.

## Worktrees
- `/home/gerar/P2` (`main`, operative app) and `/home/gerar/P2-Implementations` (development).
- `P2-Test_Imp` is retired and its worktree was removed on 2026-12-28; never reuse it.

## Decisions
- 2026-12-28: two-worktree flow, one default verification tier, owner-chosen approval mode and the 50% `ctx` rule (`AGENTS.md`).
- 2026-12-28: `pi` delegates directly to per-run worker models plus skills.
- 2026-12-28: the 15 subagent files were removed; their unique rules moved to `.opencode/skills/` and `AGENTS.md`.
  Their enforced permissions are gone, so set limits in each worker platform.
- Open: Constitution principle 4 says "integration worktree". `P2` on `<impl-branch>Test` fills that role; rewording needs an OpenSpec change.

## Pitfalls
- `~/p2-local/credentials.json` is stale (password and TOTP seed). Use the owner's authenticator; repeated failures lock the account.
- `dms_control` is owned by `postgres`; dumps, restores and migrations run as `postgres`, after a verified backup.
- `start_lan.py` refuses to start if `backend/.env` defines app keys missing from `lan.json`, or if an origin is missing from the leaf SAN.
- Laptop works but phone fails: check the Windows firewall device-IP rule. Avoid `netsh portproxy`; it breaks login throttling.
- `launch_lan.sh --check` stops a running `:8443` and does not restart it; run it only when the app may go down.
- `clean_db` does not truncate `secciones`; tests need unique GENERAL sections.
- `pnpm test -- <filter>` ignores the filter; use `pnpm vitest run <file>`.
- `test_metricas_volumen` can fail on timing in the full suite but passes alone; `App`/`LoginPage` tests can flake under load.
- Contract tests can create `hashrelation/s01/t25/__pycache__/`; delete it, never commit it.
