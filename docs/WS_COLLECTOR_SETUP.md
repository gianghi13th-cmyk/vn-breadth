# VN-Breadth WebSocket Collector — installation on VPS

Tested protocol is based on the 2026-11-18 user session, not on assumed REST endpoints.
The collector connects to WSS, synchronizes Avro schemas, subscribes to NEO Market Stream,
then stores index/stock/session data in **existing** `data/vn_breadth.db` as new tables.
It never sends JWT or makes trading orders.

## Files

- `src/data/ws_collector.py`: collector module; place under existing project root
- `deploy/vn-breadth-ws.service`: systemd service unit

## Install (in VPS terminal)

```bash
cd /root/neo-api-project
source .venv/bin/activate
python -m pip install avro websocket-client
python -m py_compile src/data/ws_collector.py
# Do not run test_ws_avro.py and collector in parallel just to collect the same stream.
sudo cp deploy/vn-breadth-ws.service /etc/systemd/system/vn-breadth-ws.service
sudo systemctl daemon-reload
sudo systemctl enable --now vn-breadth-ws.service
sudo systemctl status vn-breadth-ws.service --no-pager
journalctl -u vn-breadth-ws.service -n 40 --no-pager
```

`systemd` keeps the process alive on your VPS even when your laptop is off. The process
only opens the WebSocket Monday–Friday 08:55–15:10 Asia/Ho_Chi_Minh. Holidays
are not automatically detected. A holiday will usually yield no data.

## Inspect records

```bash
cd /root/neo-api-project
.venv/bin/python - <<'PY'
import sqlite3
c=sqlite3.connect('data/vn_breadth.db')
for t in ['ws_index_snapshots','ws_stock_snapshots','ws_market_sessions']:
    print(t, c.execute(f'SELECT COUNT(*) FROM {t}').fetchone()[0])
for row in c.execute('SELECT trading_date,index_code,COUNT(*),MAX(source_ts) FROM ws_index_snapshots GROUP BY trading_date,index_code ORDER BY trading_date DESC,index_code'):
    print(row)
c.close()
PY
```

## Restart / stop

```bash
sudo systemctl restart vn-breadth-ws.service
sudo systemctl stop vn-breadth-ws.service
sudo systemctl disable vn-breadth-ws.service # optional, prevents boot autostart
```

## Data validity and limitations

- Schema 2 (`marketInfo`) has a trustworthy source date `dateString` and source time `indexTime`;
  we only store rows where that trading date matches local observed date.
- Schema 3 (`stockInfo`) lacks a source timestamp. Store only when collected with `observed_at`.
- Store one minute-level snapshot per index and stock using UPSERT, latest within that minute.
- Schema 26 session status is retained as a separate stream evidence table; status timestamps
  may not equal the receive time. Schema 10 indexVolume frames are deliberately not used
  to calculate market breadth because they lack advances/declines.
- After five different *actual* session dates with index data in SQLite, you can claim five
  source-dated index sessions. The collector does not retroactively fetch past sessions.
- Current Streamlit dashboard still reads the old REST tables: integrating the new tables
  is a separate task.
