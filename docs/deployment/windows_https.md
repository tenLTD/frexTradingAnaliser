# Windows VPS HTTPS (Caddy reverse proxy)

Use this before exposing the dashboard beyond RDP. The backend keeps Basic Auth
(`DASHBOARD_USERNAME` / `DASHBOARD_PASSWORD` in `backend/.env`); Caddy only adds TLS.

## Preconditions
- `TRADING_MODE=demo`, `LIVE_TRADING_ENABLED=false`, `AUTOMATION_ENABLED=false`, `MT5_ALLOW_EXECUTION=false`.
- A domain pointing (A record) to the VPS public IP.
- Firewall/provider security group allows TCP 80 and 443; do NOT open TCP 8000 publicly.

## 1) Install Caddy
```powershell
winget install --id Caddy.Caddy -e
```
Verify: `caddy version`.

## 2) Configure
```powershell
Copy-Item C:\frexTradingAnaliser\deploy\Caddyfile.windows.example C:\frexTradingAnaliser\deploy\Caddyfile
notepad C:\frexTradingAnaliser\deploy\Caddyfile
```
Replace `dashboard.example.com` with your real domain. Keep `reverse_proxy 127.0.0.1:8000`.

## 3) Bind Uvicorn to localhost only
Restart Uvicorn with `--host 127.0.0.1` (dashboard still works on `http://127.0.0.1:8000/` inside RDP):
```powershell
Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object { $_.CommandLine -like '*uvicorn*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
Start-Process -FilePath "C:\Python311\python.exe" -ArgumentList "-m uvicorn app.main:app --host 127.0.0.1 --port 8000" -WorkingDirectory "C:\frexTradingAnaliser\backend" -WindowStyle Hidden -RedirectStandardOutput "$env:TEMP\uvicorn.log" -RedirectStandardError "$env:TEMP\uvicorn.err.log"
```

## 4) Start Caddy
```powershell
Start-Process -FilePath "caddy" -ArgumentList "run","--config","C:\frexTradingAnaliser\deploy\Caddyfile" -WorkingDirectory "C:\frexTradingAnaliser\deploy" -WindowStyle Hidden -RedirectStandardOutput "$env:TEMP\caddy.log" -RedirectStandardError "$env:TEMP\caddy.err.log"
```
Caddy obtains and renews a Let's Encrypt certificate automatically on 80/443.

## 5) Verify
Open `https://<your-domain>/` → Basic Auth (`DASHBOARD_USERNAME` / `DASHBOARD_PASSWORD`) → dashboard.
Check: `Get-Content "$env:TEMP\caddy.err.log" -Tail 30`.

## Notes
- No domain yet? Use self-signed TLS or keep RDP-only until a domain is available; do not expose plain HTTP.
- Never put `DASHBOARD_PASSWORD` in `Caddyfile` or git.
- `/docs` and `/openapi.json` stay behind the same Basic Auth; firewall must block port 8000 from outside.
