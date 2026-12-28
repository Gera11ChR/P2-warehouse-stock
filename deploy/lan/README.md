# DMS-TELECOM — LAN mode runbook (`red-deploy`)

**Change:** `openspec/changes/archive/2026-12-red-deploy/` (REQ-NET-003, REQ-OPS-003). Owner-executed. Run every step from the **promoted `main` worktree** (`/home/gerar/P2`). Switching the real LAN on is task T06 and needs the owner's explicit final go-ahead.

LAN mode is one process: uvicorn with TLS on `<LAN_HOST>:8443`, `P2_ENV=production`, serving the API and the built frontend from the same origin. PostgreSQL, the loopback backend (`:8000`) and Vite (`:5173`) are **never** exposed to the LAN.

Placeholders:
- `<LAN_HOST>`: the host's fixed LAN IP (D3). Reserve it in the router's DHCP so it never changes.
- `<DEVICE_IP>`: an authorized operator device. Reserve it in DHCP too, because the firewall rule names it.
- `<PRIVATE_DIR>`: a private folder outside Git, e.g. `/home/gerar/p2-local`.

## 1. Prerequisites
- Windows 11 22H2 or newer for mirrored networking (§5A). Otherwise use the portproxy fallback (§5B) and read its warning.
- `main` contains `red-deploy`. `backend/.venv` was synced with `uv sync --locked --extra dev`.
- The persistent MFA key and the tenant-secrets file of the current runtime are available. **Never generate a new MFA key**: existing MFA enrolments would become unreadable.

## 2. Build the frontend
```bash
cd /home/gerar/P2/frontend && pnpm install --frozen-lockfile && pnpm build
```
The bundle uses the relative `/api/v1` base. Do not set `VITE_API_BASE_URL` for LAN mode.

## 3. Certificates (D2)
```bash
/home/gerar/P2/backend/.venv/bin/python -B /home/gerar/P2/backend/scripts/lan_cert.py \
  --out <PRIVATE_DIR>/lan-pki --host <LAN_HOST>
```
- The script creates `ca.key`/`ca.pem` once (10 years), then `server.key`/`server.pem` (≤ 825 days, SAN = `<LAN_HOST>`). Keys are `0600`. It refuses any folder inside Git.
- Write down the printed `ca_sha256` fingerprint. You will check it on each device.
- `ca.key` never leaves the host. `ca.pem` is public: copy it to devices by USB or a local share.
- **Renewal:** re-run the same command before `server_not_after`. The CA is reused, so devices need nothing new. Then restart (§8). `--force-ca` replaces the CA, and every device must then re-install it.

## 4. Private config
```bash
cp /home/gerar/P2/deploy/lan/lan.example.json <PRIVATE_DIR>/lan.json
chmod 600 <PRIVATE_DIR>/lan.json   # then replace every <...> placeholder
```
- `ALLOWED_ORIGINS` must be exactly `https://<LAN_HOST>:8443`. Every browser, including one on the host itself, must use that URL: other URLs fail the CSRF origin check.
- The database URLs must point to `127.0.0.1`, `localhost`, `::1` or a Unix socket. The launcher refuses any other host.
- `backend/.env` (the development file) is also read by the application. Every `P2_*`/`ALLOWED_ORIGINS` key defined there must be set explicitly in `lan.json`, otherwise the launcher refuses with `dotenv_key_not_in_config`. This keeps development values out of LAN mode. The launcher reads only the key names, never the values, using python-dotenv's key syntax (`export`, quoted keys).
- `LAN_BIND_HOST`: `0.0.0.0` for mirrored mode (§5A), or the WSL address for portproxy (§5B).
- Dry run, which checks everything and starts nothing:
  ```bash
  /home/gerar/P2/backend/.venv/bin/python -B /home/gerar/P2/backend/scripts/start_lan.py --config <PRIVATE_DIR>/lan.json --check
  ```
  A refusal prints only a code, e.g. `LAN_LAUNCH_REFUSED: tls_san_mismatch`.

## 5. Expose port 8443 to the authorized devices only (D6)
Each rule admits **only explicit device IPs**, never a subnet, range or `Any`.

First, audit what WSL listens on. In mirrored mode, anything bound to a non-loopback address can become reachable:
```bash
ss -ltn    # 5432, 8000 and 5173 must show only 127.0.0.1 / ::1; only 8443 may show 0.0.0.0
sudo -u postgres psql -Atc "SHOW listen_addresses;"   # must be localhost (or 127.0.0.1)
```

### 5A. Mirrored networking (recommended)
Mirrored mode keeps each device's real IP, which the per-source login throttle needs (REQ-SEC-003).
1. In `%UserProfile%\.wslconfig`:
   ```ini
   [wsl2]
   networkingMode=mirrored
   ```
   Then run `wsl --shutdown` from PowerShell and reopen WSL.
2. In an elevated PowerShell, make sure the WSL Hyper-V firewall blocks inbound traffic by default, then allow 8443 from the device(s):
   ```powershell
   $wsl = '{40E0AC32-46A5-438A-A0B2-2B479E8F2E90}'
   Get-NetFirewallHyperVVMSetting -PolicyStore ActiveStore -Name $wsl   # DefaultInboundAction must be Block
   Set-NetFirewallHyperVVMSetting -Name $wsl -DefaultInboundAction Block
   New-NetFirewallHyperVRule -Name DMS-LAN-8443 -DisplayName "DMS-TELECOM LAN 8443" `
     -Direction Inbound -VMCreatorId $wsl -Protocol TCP -LocalPorts 8443 `
     -RemoteAddresses <DEVICE_IP> -Action Allow
   ```
3. Toggle access:
   | Want | Command |
   |---|---|
   | Host-only (no LAN device) | `Set-NetFirewallHyperVRule -Name DMS-LAN-8443 -Enabled False` |
   | One device | `Set-NetFirewallHyperVRule -Name DMS-LAN-8443 -RemoteAddresses <DEVICE_IP> -Enabled True` |
   | Listed devices | `Set-NetFirewallHyperVRule -Name DMS-LAN-8443 -RemoteAddresses <IP1>,<IP2> -Enabled True` |
   | Inspect | `Get-NetFirewallHyperVRule -Name DMS-LAN-8443` |
4. Remove: `Remove-NetFirewallHyperVRule -Name DMS-LAN-8443`. To leave mirrored mode, delete the `networkingMode` line and run `wsl --shutdown`.

### 5B. Portproxy fallback (NAT mode)
> **Warning: degraded REQ-SEC-003.** `netsh portproxy` is a TCP proxy. The backend sees every device as the Windows host's WSL-side address, so all authorized devices share one login-throttle bucket: 20 failed logins in 15 min from any of them block all of them for 15 min. Use this mode only if the owner accepts it, with as few devices as possible.
1. In WSL, get the WSL address and set `LAN_BIND_HOST` to it: `hostname -I | awk '{print $1}'`. It can change after a reboot; repeat this step and step 2 when it does.
2. In an elevated PowerShell:
   ```powershell
   netsh interface portproxy add v4tov4 listenaddress=<LAN_HOST> listenport=8443 connectaddress=<WSL_IP> connectport=8443
   New-NetFirewallRule -Name DMS-LAN-8443 -DisplayName "DMS-TELECOM LAN 8443" -Direction Inbound `
     -Protocol TCP -LocalPort 8443 -LocalAddress <LAN_HOST> -RemoteAddress <DEVICE_IP> -Action Allow
   ```
3. Toggle access: `Disable-NetFirewallRule -Name DMS-LAN-8443` (host-only) · `Set-NetFirewallRule -Name DMS-LAN-8443 -RemoteAddress <IP1>,<IP2>` then `Enable-NetFirewallRule -Name DMS-LAN-8443` (devices) · `Get-NetFirewallRule -Name DMS-LAN-8443 | Get-NetFirewallAddressFilter` (inspect).
4. Remove: `Remove-NetFirewallRule -Name DMS-LAN-8443` and `netsh interface portproxy delete v4tov4 listenaddress=<LAN_HOST> listenport=8443`.

Never add a rule for 5432, 8000 or 5173.

## 6. Install the CA on each authorized device
First check that the fingerprint matches `ca_sha256` from §3.
- **Windows:** `certutil -user -addstore Root ca.pem` (current user), or run `certutil -addstore Root ca.pem` as administrator for the whole machine.
- **macOS:** `sudo security add-trusted-cert -d -r trustRoot -k /Library/Keychains/System.keychain ca.pem`.
- **Android:** Settings → Security → Encryption & credentials → Install a certificate → CA certificate.
- **iOS/iPadOS:** open `ca.pem`, install the profile, then Settings → General → About → Certificate Trust Settings → enable "DMS-TELECOM LAN CA".
- **Firefox:** on Windows/macOS it uses the system store when `security.enterprise_roots.enabled` is on; otherwise import the CA in Settings → Privacy & Security → Certificates.

Never tell operators to click through a certificate warning. A warning means the CA is missing or the address is wrong.

## 7. Start, check, stop
```bash
/home/gerar/P2/backend/.venv/bin/python -B /home/gerar/P2/backend/scripts/start_lan.py --config <PRIVATE_DIR>/lan.json
curl --cacert <PRIVATE_DIR>/lan-pki/ca.pem https://<LAN_HOST>:8443/api/v1/health   # {"status":"ok"}
kill -TERM -- -"$(cat <PRIVATE_DIR>/lan.pid)"                                        # stop (process group)
```
Before stopping, check that the PID file is not stale: `ps -o pid,pgid,cmd -p "$(cat <PRIVATE_DIR>/lan.pid)"` must show `uvicorn app.main:app`. If it doesn't, do not send the signal.
The launcher writes `lan.pid` and `lan.log` (both `0600`) next to the config, and refuses to start if 8443 is already taken. The loopback runtime (`/home/gerar/p2-local/start_backend.py`, `:8000`) is independent. Both may run at once against the same databases with the same MFA key. Whether `:8000` keeps running is the owner's choice.

Acceptance from one authorized device: open `https://<LAN_HOST>:8443`, log in, complete an MFA step-up and open an inventory page. From an **unauthorized** device the port must not answer.

## 8. Rollback (no database change)
1. Stop LAN mode: `kill -TERM -- -"$(cat <PRIVATE_DIR>/lan.pid)"`, then check that `ss -ltn | grep 8443` prints nothing.
2. Remove the exposure: §5A.4 or §5B.4.
3. If the loopback backend was stopped, restart it: `/home/gerar/P2/backend/.venv/bin/python -B /home/gerar/p2-local/start_backend.py`.
4. Optional: remove the CA from devices.

Inventory, accounts, audit history and the tenant databases are not touched by LAN mode. Rolling back restores the loopback-only state exactly.
