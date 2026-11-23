"""Read externally sourced, real daily close history for optional MA research."""
from __future__ import annotations

import csv
from pathlib import Path


def read_daily_price_csv(path, *, max_bytes=16_000_000, max_rows=250_000):
    """Load date,symbol,close_price[,sector] without manufacturing prices.

    The file is local to the user's VPS, not bundled with the repository.
    Historical close prices must be checked against their licensed source.
    """
    source = Path(path)
    if not source.is_file():
        return [], f"Chưa có tệp dữ liệu lịch sử tại {source.name}."
    if source.stat().st_size > max_bytes:
        return [], "Tệp dữ liệu lịch sử vượt giới hạn 16 MB."
    with source.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        required = {"trading_date", "symbol", "close_price"}
        if not reader.fieldnames or not required <= set(reader.fieldnames):
            return [], "CSV cần các cột trading_date,symbol,close_price (sector tùy chọn)."
        rows = []
        for item in reader:
            rows.append({name: item.get(name) for name in
                         ("trading_date", "symbol", "close_price", "sector")})
            if len(rows) > max_rows:
                return [], "Vượt giới hạn 250.000 bản ghi lịch sử."
    return rows, None
