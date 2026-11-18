"""Safe rolling-ten-session retention for VN-Breadth WebSocket snapshots.

This is deliberately a separate nightly one-shot, NOT part of the real-time
collector. It never calls any NEO endpoint and never touches credentials.

- A session counts only if both VNINDEX and VN30 have an index snapshot.
- Keep the ten newest eligible session dates, retaining incomplete newer days.
- Before deleting older detail, summarize all observations and archive expired
  raw rows as compressed JSON Lines with original columns intact.
- Keep at most two archives. Summary rows are retained indefinitely.
- SQLite DELETE releases pages for reuse; it does not guarantee OS file shrinks.
"""
from __future__ import annotations

import argparse
import gzip
import json
import os
import sqlite3
import sys
from datetime import datetime, time as clock_time
from pathlib import Path
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Asia/Ho_Chi_Minh")
ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DB = ROOT / "data" / "vn_breadth.db"
DEFAULT_ARCHIVES = ROOT / "backups" / "retention"
DETAIL = {
    "ws_index_snapshots": "trading_date",
    "ws_stock_snapshots": "observed_date",
    "ws_market_sessions": "substr(received_at, 1, 10)",
}


class RetentionError(RuntimeError):
    pass


def safe_time(now: datetime) -> bool:
    local = now.astimezone(TZ)
    # Only after collection has ended. This also protects the session if
    # someone manually runs --apply in the middle of a trading day.
    return not (local.weekday() < 5 and clock_time(8, 50) <= local.time().replace(tzinfo=None) < clock_time(16, 0))


def exists(conn: sqlite3.Connection, name: str) -> bool:
    return bool(conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
    ).fetchone())


def complete_days(conn: sqlite3.Connection) -> list[str]:
    # Require both core index series; a stock-only or one-index partial day
    # must never evict a valid historic market session.
    return [r[0] for r in conn.execute("""
        SELECT trading_date FROM ws_index_snapshots
        WHERE index_code IN ('VNINDEX', 'VN30')
        GROUP BY trading_date
        HAVING COUNT(DISTINCT index_code) = 2
        ORDER BY trading_date DESC
    """)]


def expiring_counts(conn: sqlite3.Connection, cutoff: str) -> dict[str, int]:
    return {table: conn.execute(
        f"SELECT COUNT(*) FROM {table} WHERE {date_expr} < ?", (cutoff,)
    ).fetchone()[0] for table, date_expr in DETAIL.items() if exists(conn, table)}


def ensure_summaries(conn: sqlite3.Connection):
    conn.execute("""CREATE TABLE IF NOT EXISTS ws_daily_index_summary (
        trading_date TEXT NOT NULL, index_code TEXT NOT NULL,
        last_source_ts TEXT NOT NULL, last_received_at TEXT NOT NULL,
        last_observed_value REAL, index_percent_change REAL,
        advances INTEGER, declines INTEGER, no_change INTEGER,
        total_volume REAL, total_value REAL, observations INTEGER NOT NULL,
        summary_updated_at TEXT NOT NULL,
        PRIMARY KEY(trading_date, index_code)
    )""")
    conn.execute("""CREATE TABLE IF NOT EXISTS ws_daily_stock_summary (
        observed_date TEXT NOT NULL, symbol TEXT NOT NULL,
        last_received_at TEXT NOT NULL, last_observed_price REAL,
        percent_price_change REAL, total_trading_volume REAL,
        total_trading_value REAL, foreign_net_value REAL,
        observations INTEGER NOT NULL, summary_updated_at TEXT NOT NULL,
        PRIMARY KEY(observed_date, symbol)
    )""")


def update_summaries(conn: sqlite3.Connection, stamp: str):
    ensure_summaries(conn)
    # These are LAST OBSERVED values, not certified closing prices. Market
    # cumulative volume/value must NOT be summed across snapshots.
    conn.execute("""
        INSERT INTO ws_daily_index_summary (
            trading_date,index_code,last_source_ts,last_received_at,
            last_observed_value,index_percent_change,advances,declines,
            no_change,total_volume,total_value,observations,summary_updated_at)
        SELECT trading_date,index_code,source_ts,received_at,index_value,
               index_percent_change,advances,declines,no_change,
               total_volume,total_value,n,?
        FROM (
            SELECT *, ROW_NUMBER() OVER (
                PARTITION BY trading_date,index_code
                ORDER BY source_ts DESC,received_at DESC
            ) AS rn,
            COUNT(*) OVER (PARTITION BY trading_date,index_code) AS n
            FROM ws_index_snapshots
        ) WHERE rn=1
        ON CONFLICT(trading_date,index_code) DO UPDATE SET
          last_source_ts=excluded.last_source_ts,
          last_received_at=excluded.last_received_at,
          last_observed_value=excluded.last_observed_value,
          index_percent_change=excluded.index_percent_change,
          advances=excluded.advances,declines=excluded.declines,
          no_change=excluded.no_change,total_volume=excluded.total_volume,
          total_value=excluded.total_value,observations=excluded.observations,
          summary_updated_at=excluded.summary_updated_at
    """, (stamp,))
    conn.execute("""
        INSERT INTO ws_daily_stock_summary (
            observed_date,symbol,last_received_at,last_observed_price,
            percent_price_change,total_trading_volume,total_trading_value,
            foreign_net_value,observations,summary_updated_at)
        SELECT observed_date,symbol,received_at,close_price,
               percent_price_change,total_trading_volume,
               total_trading_value,foreign_net_value,n,?
        FROM (
            SELECT *, ROW_NUMBER() OVER (
                PARTITION BY observed_date,symbol
                ORDER BY received_at DESC,minute_bucket DESC
            ) AS rn,
            COUNT(*) OVER (PARTITION BY observed_date,symbol) AS n
            FROM ws_stock_snapshots
        ) WHERE rn=1
        ON CONFLICT(observed_date,symbol) DO UPDATE SET
          last_received_at=excluded.last_received_at,
          last_observed_price=excluded.last_observed_price,
          percent_price_change=excluded.percent_price_change,
          total_trading_volume=excluded.total_trading_volume,
          total_trading_value=excluded.total_trading_value,
          foreign_net_value=excluded.foreign_net_value,
          observations=excluded.observations,
          summary_updated_at=excluded.summary_updated_at
    """, (stamp,))


def archive_expiring(conn: sqlite3.Connection, cutoff: str, folder: Path, stamp: str) -> tuple[Path, dict[str, int]]:
    folder.mkdir(parents=True, exist_ok=True)
    name = f"expired_before_{cutoff.replace('-', '')}_{stamp.replace(':', '').replace('-', '')}.jsonl.gz"
    out = folder / name
    tmp = folder / (name + ".part")
    totals = {}
    try:
        with gzip.open(tmp, "wt", encoding="utf-8", compresslevel=6) as gz:
            gz.write(json.dumps({"kind": "manifest", "format": 1,
                                 "retention_cutoff_exclusive": cutoff,
                                 "created_at": stamp}, ensure_ascii=False) + "\n")
            for table, date_expr in DETAIL.items():
                if not exists(conn, table):
                    continue
                cursor = conn.execute(
                    f"SELECT * FROM {table} WHERE {date_expr} < ? ORDER BY {date_expr}", (cutoff,)
                )
                columns = [desc[0] for desc in cursor.description]
                n = 0
                for values in cursor:
                    gz.write(json.dumps({"table": table, "row": dict(zip(columns, values))},
                                        ensure_ascii=False, separators=(",", ":")) + "\n")
                    n += 1
                totals[table] = n
        os.replace(tmp, out)
        return out, totals
    finally:
        if tmp.exists():
            tmp.unlink()


def rotate_archives(folder: Path, keep: int = 2):
    archives = sorted(folder.glob("expired_before_*.jsonl.gz"), key=lambda p: p.stat().st_mtime, reverse=True)
    for old in archives[keep:]:
        old.unlink()


def execute(db: Path, archives: Path, *, keep: int = 10, apply: bool = False,
            now: datetime | None = None) -> dict:
    if keep != 10:
        raise RetentionError("This tested deployment is locked to exactly 10 sessions")
    now = now or datetime.now(TZ)
    if now.tzinfo is None:
        raise RetentionError("now must be timezone aware")
    if apply and not safe_time(now):
        raise RetentionError("Refusing cleanup while the trading/collection session may be running")
    if not db.is_file():
        raise RetentionError(f"SQLite database not found: {db}")
    con = sqlite3.connect(f"file:{db}?mode={'rw' if apply else 'ro'}", uri=True, timeout=30)
    try:
        con.execute("PRAGMA busy_timeout=30000")
        for table in ("ws_index_snapshots", "ws_stock_snapshots"):
            if not exists(con, table):
                raise RetentionError(f"Required table missing: {table}")
        days = complete_days(con)
        cutoff = days[keep - 1] if len(days) > keep else None
        removed = expiring_counts(con, cutoff) if cutoff else {}
        report = {"mode": "apply" if apply else "dry-run", "eligible_sessions": len(days),
                  "keep_sessions": keep, "cutoff_inclusive": cutoff,
                  "expired_rows": removed, "archived": None,
                  "status": "no-prune-needed" if not any(removed.values()) else "would-prune"}
        if not apply:
            return report
        con.execute("BEGIN IMMEDIATE")
        # Under the write lock, calculate again so the selected horizon is
        # consistent even if another application committed after dry-run read.
        days = complete_days(con)
        cutoff = days[keep - 1] if len(days) > keep else None
        removed = expiring_counts(con, cutoff) if cutoff else {}
        stamp = now.astimezone(TZ).strftime("%Y-%m-%dT%H:%M:%S%z")
        update_summaries(con, stamp)
        archive_path = None
        if cutoff and any(removed.values()):
            archive_path, saved = archive_expiring(con, cutoff, archives, stamp)
            if any(saved.get(k, 0) != v for k, v in removed.items()):
                raise RetentionError("Archive counts do not match; no deletes committed")
            for table, date_expr in DETAIL.items():
                if exists(con, table):
                    con.execute(f"DELETE FROM {table} WHERE {date_expr} < ?", (cutoff,))
        con.commit()
        if archive_path:
            # Only after a successful commit can older archives be rotated.
            rotate_archives(archives, keep=2)
        report.update({"eligible_sessions": len(days), "cutoff_inclusive": cutoff,
                       "expired_rows": removed,
                       "archived": str(archive_path) if archive_path else None,
                       "status": "pruned" if archive_path else "summaries-updated"})
        # Do not VACUUM: after deletion SQLite reuses freed pages; VACUUM
        # would require temporary disk capacity and can compete with the UI.
        return report
    except Exception:
        if con.in_transaction:
            con.rollback()
        raise
    finally:
        con.close()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="VN-Breadth rolling 10-session SQLite retention")
    ap.add_argument("--db", type=Path, default=DEFAULT_DB)
    ap.add_argument("--archives", type=Path, default=DEFAULT_ARCHIVES)
    ap.add_argument("--apply", action="store_true", help="Actually apply, only after trading hours")
    ap.add_argument("--sessions", type=int, default=10)
    args = ap.parse_args(argv)
    try:
        result = execute(args.db, args.archives, keep=args.sessions, apply=args.apply)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (RetentionError, sqlite3.Error, OSError) as err:
        print("RETENTION ERROR:", err, file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
