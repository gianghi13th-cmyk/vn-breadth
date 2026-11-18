# VN-Breadth WebSocket Dashboard

- This add-on creates only `src/app/ws_dashboard.py`. It does not replace the existing Streamlit dashboard, WebSocket collector or SQLite database.
- Expected DB: `data/vn_breadth.db`, with tables `ws_index_snapshots` and `ws_stock_snapshots` from the WebSocket collector.
- Requires Python packages `streamlit`, `pandas`, `plotly` already installed in the project `.venv`.

## Installation on VPS

1. Upload `VN_Breadth_WS_Dashboard.zip` into `/root/neo-api-project` using VS Code Remote SSH Explorer.
2. Open terminal and run:

```bash
cd /root/neo-api-project
source .venv/bin/activate
python -m zipfile -e VN_Breadth_WS_Dashboard.zip .
python -m py_compile src/app/ws_dashboard.py
```

3. Run separately from existing port 8501 app:

```bash
python -m streamlit run src/app/ws_dashboard.py \
  --server.address 127.0.0.1 --server.port 8502 --server.headless true
```

4. Port forward 8502 in VS Code Remote SSH, then view `http://localhost:8502` in the local browser. Close dashboard with Ctrl+C; the systemd collector will continue working.

## Data interpretation

- Breadth Ratio = Advances / (Advances + Declines) * 100, excluding unchanged stocks.
- One minute bucket per index, so each row is not a trading session.
- Days with two indices are not necessarily complete sessions; inspect data coverage and end-of-day snapshots.
- Index source date/time is from the NEO feed; stock timestamps are receiver times.
- Data is read from SQLite with read-only connection. Browser refreshes every 30 seconds while open.
