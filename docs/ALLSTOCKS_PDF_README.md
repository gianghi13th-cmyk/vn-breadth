# VN-Breadth full VNINDEX + VN30 and PDF upgrade

## What this upgrade changes

- Gets full **HOSE ordinary stock** membership for `VNINDEX` and `VN30` through the read-only VPBankS NEO `GET /stock/stockDetailByIndex` API.
- JWT comes from `POST https://external.vpbanks.com.vn/auth/token`, using existing `VPBANKS_USERNAME` and `VPBANKS_PASSWORD` in `.env`. Passwords/JWT never enter log output, SQLite, or dashboard.
- Paginates the NEO response, checks response record count, requires nontrivial VNINDEX/VN30 groups and checks that VN30 is a subset of VNINDEX.
- Subscribes each unique VNINDEX stock once using WS batches of 40 symbols with short pauses. A high number of subscriptions may be throttled by the provider; check actual received symbol coverage.
- The existing **index stream** VNINDEX/VN30 stays the basis for market breadth, even when stock subscriptions are incomplete.
- Saves market index per minute, ordinary stock quotes in rolling 5-minute buckets. Maintains existing tables; keeps data from prior dates intact.
- Refreshes the membership list once every trading day when the collector wakes in its existing 08:55-15:10 weekday window. API errors fall back to prior validated cache / pilot config; logs clearly indicate fallback.
- Adds `ws_universe_membership` table and `data/ws_universe_cache.json` (both non-secret), enabling as-of universe coverage checks.
- Adds group filters and PDF report export in `src/app/ws_dashboard.py`.

## Important reliability limits

- The NEO stream server's number-of-symbols limit is **not documented** in the public pages checked. An attempted subscription is not proof that every symbol was accepted. Dashboard shows actually received vs expected, and can warn about missing members.
- A bad REST response never silently replaces a previously validated full constituent list. Cached membership may be stale; dashboard warns when as-of dates differ.
- There are NO invented price observations for symbols that did not produce WebSocket data. Stock quotes have **received_at** but the schema 3 payload does not expose source timestamps.
- Index values are provider's index-level breadth, not derived by counting the stock watchlist.
- For the first day, 2026-11-18, the collector began around 10:06:45, so this date is not guaranteed to be a full market session. PDF labels partial coverage; 5+ sessions are still required to verify a multi-session conclusion.
- No broker orders, MFA, or financial account transactions are used.

## Install / Upgrade

Upload `VN_Breadth_AllStocks_PDF.zip` in the **root** `/root/neo-api-project`.

```bash
cd /root/neo-api-project
python3 -m zipfile -e VN_Breadth_AllStocks_PDF.zip .
bash vn_breadth_allstocks_pdf/install.sh
```

The script backs up old code and SQLite first, runs offline unit tests, and restarts the existing systemd collector. It never replaces `.env` or the existing SQLite database. The systemd service continues to run on the same weekday window; there is no new cron rule. The backup directory appears in the script's SUCCESS output.

### Check the actual scope

```bash
journalctl -u vn-breadth-ws.service -n 25 --no-pager -l
```

Look for lines:
- `NEO universe refreshed: VNINDEX=<n>, VN30=30, ...` (full membership discovery succeeded)
- `Active stock subscription: <n> distinct HOSE stocks; NEO verified ...`
- `SCHEMA SYNC OK ... stockInfo=<n> symbols/<c> chunks ...`
- `Saved batches: index=... stock=...` (data captured)

If it says `static fallback` or `cached from <older date>`, do not claim full coverage; inspect auth and REST access.

### Dashboard and PDF

```bash
source .venv/bin/activate
python -m streamlit run src/app/ws_dashboard.py --server.address 127.0.0.1 --server.port 8502 --server.headless true
```

Use VS Code Remote SSH port forwarding 8502, open `http://localhost:8502`.
Choose date and index; below the charts choose all VNINDEX / VN30 only / VNINDEX excluding VN30. Click **Tải báo cáo phân tích PDF** to download the finished Vietnamese report. Unicode PDF uses a system DejaVu/Noto/Liberation Sans font. Installer attempts to install `fonts-dejavu-core` if none is available.

The dashboard reads SQLite in read-only mode. It does not trigger or stop collection.

## Security

Never publish `.env`, `.venv`, JWTs, broker credentials, sensitive IPs, or real account data. Restrict dashboard to VS Code SSH port forwarding or an authenticated HTTPS reverse proxy.
