"""VN-Breadth: NEO stock-stream -> Avro -> SQLite collector.

Run from project root: python -m src.data.ws_collector
NEO Market Stream protocol confirmed in user's test on 2026-11-18:
WSS -> {type:sync,data:""} -> receive compressed Avro schemas -> SHA1 ack
-> binary schema 101/0 -> subscribe -> Avro messages (schema 2/3/26).

No credentials or trading APIs. The collector uses NEO market data only.
"""

from __future__ import annotations

import base64
import hashlib
import json
import logging
import math
import signal
import sqlite3
import threading
import time
import zlib
from datetime import datetime, time as dtime
from io import BytesIO
from pathlib import Path
from zoneinfo import ZoneInfo

import websocket

ROOT = Path(__file__).resolve().parents[2]
DB_FILE = ROOT / "data" / "vn_breadth.db"
WS_URL = "wss://neoapi.vpbanks.com.vn/stock-stream/broker"
TZ = ZoneInfo("Asia/Ho_Chi_Minh")
START = dtime(8, 55)
END = dtime(15, 10)
FLUSH_SECONDS = 10
PING_SECONDS = 30
RECONNECT_SECONDS = 10
SCHEMA_SYNC_ID = 101
INDEXES = ("VNINDEX", "VN30")
# The 30-member watchlist is optional enrichment. VNINDEX/VN30 market breadth
# comes from NEO's official index snapshots, not from this watchlist.
STOCK_FILE = ROOT / "config" / "vn30_symbols.txt"
DEFAULT_STOCKS = ("FPT", "HPG", "VPB")


def load_stocks(path: Path = STOCK_FILE) -> tuple[str, ...]:
    if not path.is_file():
        return DEFAULT_STOCKS
    import re
    values = []
    for line in path.read_text(encoding="utf-8").splitlines():
        symbol = line.partition("#")[0].strip().upper()
        if not symbol:
            continue
        if not re.fullmatch(r"[A-Z0-9]{2,8}", symbol):
            raise ValueError(f"Invalid stock symbol in {path.name}: {symbol!r}")
        if symbol not in values:
            values.append(symbol)
    if not (1 <= len(values) <= 40):
        raise ValueError("Expected 1 to 40 stock symbols")
    return tuple(values)


STOCKS = load_stocks()
UNIVERSE_STATUS = "fallback"
LOG = logging.getLogger("vn_breadth_ws")
STOP = threading.Event()


def now_vn() -> datetime:
    return datetime.now(TZ)


def in_collecting_window(dt: datetime | None = None) -> bool:
    dt = dt or now_vn()
    return dt.weekday() < 5 and START <= dt.time().replace(tzinfo=None) <= END


def is_active_market(dt: datetime) -> bool:
    """Only used to detect a stalled socket (not proof a market is open)."""
    t = dt.time().replace(tzinfo=None)
    return dtime(9, 10) <= t <= dtime(11, 25) or dtime(13, 5) <= t <= dtime(14, 40)


def as_number(value):
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (ValueError, TypeError, OverflowError):
        return None
    return number if math.isfinite(number) else None


def as_count(value):
    num = as_number(value)
    if num is None or num < 0 or not num.is_integer():
        return None
    return int(num)


def clean_json(obj: dict) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"), default=str)


def init_db(conn: sqlite3.Connection) -> None:
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=10000")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS ws_index_snapshots (
            index_code TEXT NOT NULL,
            trading_date TEXT NOT NULL,
            minute_bucket TEXT NOT NULL,
            source_ts TEXT NOT NULL,
            received_at TEXT NOT NULL,
            index_value REAL NOT NULL,
            index_change REAL,
            index_percent_change REAL,
            advances INTEGER NOT NULL,
            declines INTEGER NOT NULL,
            no_change INTEGER,
            total_volume REAL,
            total_value REAL,
            market_status TEXT,
            raw_json TEXT NOT NULL,
            PRIMARY KEY (index_code, minute_bucket)
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS ws_stock_snapshots (
            symbol TEXT NOT NULL,
            observed_date TEXT NOT NULL,
            minute_bucket TEXT NOT NULL,
            received_at TEXT NOT NULL,
            close_price REAL NOT NULL,
            price_change REAL,
            percent_price_change REAL,
            ref_price REAL,
            total_trading_volume REAL,
            total_trading_value REAL,
            foreign_net_value REAL,
            raw_json TEXT NOT NULL,
            PRIMARY KEY (symbol, minute_bucket)
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS ws_market_sessions (
            market_code TEXT NOT NULL,
            source_time TEXT NOT NULL,
            market_status TEXT NOT NULL,
            received_at TEXT NOT NULL,
            raw_json TEXT NOT NULL,
            PRIMARY KEY (market_code, source_time, market_status)
        )
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_ws_index_date ON ws_index_snapshots(trading_date, index_code)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_ws_stock_date ON ws_stock_snapshots(observed_date, symbol)")
    conn.commit()


def index_row(data: dict, observed: datetime):
    """Schema 2 only. Source date/time explicitly supplied by the market feed."""
    index = str(data.get("indexCode") or "").upper()
    if index not in INDEXES:
        return None
    try:
        source_dt = datetime.strptime(
            f'{data["dateString"]}T{data["indexTime"]}',
            "%Y-%m-%dT%H:%M:%S",
        ).replace(tzinfo=TZ)
    except (ValueError, TypeError, KeyError):
        return None
    # Prevent mistaken backfill when a server returns stale data; record only
    # a source-dated observation for today's active session.
    if source_dt.date() != observed.date():
        return None
    value = as_number(data.get("indexValue"))
    adv = as_count(data.get("advances"))
    dec = as_count(data.get("declines"))
    if value is None or adv is None or dec is None:
        return None
    minute = source_dt.replace(second=0, microsecond=0).isoformat(timespec="minutes")
    return (
        index, source_dt.date().isoformat(), minute,
        source_dt.isoformat(timespec="seconds"), observed.isoformat(timespec="seconds"),
        value, as_number(data.get("indexChange")),
        as_number(data.get("indexPercentChange")), adv, dec,
        as_count(data.get("noChange")),
        as_number(data.get("totalVolume")), as_number(data.get("totalValue")),
        str(data.get("marketStatus") or ""), clean_json(data),
    )


def stock_row(data: dict, observed: datetime):
    """Schema 3 has no source timestamp: store observed_at, not fabricated source time."""
    symbol = str(data.get("symbol") or "").upper()
    value = as_number(data.get("closePrice"))
    if symbol not in STOCKS or value is None:
        return None
    # One latest observation for each five-minute interval, even when a
    # thinly traded symbol emits nothing exactly on minute 00/05/10.
    bucket_minute = (observed.minute // 5) * 5
    minute = observed.replace(minute=bucket_minute, second=0, microsecond=0).isoformat(timespec="minutes")
    return (
        symbol, observed.date().isoformat(), minute,
        observed.isoformat(timespec="seconds"), value,
        as_number(data.get("priceChange")),
        as_number(data.get("percentPriceChange")), as_number(data.get("refPrice")),
        as_number(data.get("totalTradingVolume")),
        as_number(data.get("totalTradingValue")),
        as_number(data.get("foreignNetValue")), clean_json(data),
    )


def session_row(data: dict, observed: datetime):
    code = str(data.get("marketCode") or "")
    status = str(data.get("marketStatus") or "")
    source_time = str(data.get("time") or "")
    if not (code and status and source_time):
        return None
    return (code, source_time, status, observed.isoformat(timespec="seconds"), clean_json(data))


class Storage:
    def __init__(self, db_file: Path = DB_FILE):
        db_file.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(db_file, timeout=10)
        init_db(self.conn)
        self.pending_index: dict[tuple[str, str], tuple] = {}
        self.pending_stock: dict[tuple[str, str], tuple] = {}
        self.pending_session: dict[tuple[str, str, str], tuple] = {}

    def accept(self, schema_id: int, data: dict) -> bool:
        observed = now_vn()
        if schema_id == 2:
            row = index_row(data, observed)
            if row is None:
                return False
            key = (row[0], row[2])
            old = self.pending_index.get(key)
            if old is None or row[3] >= old[3]:
                self.pending_index[key] = row
            return True
        if schema_id == 3:
            # Store the latest observed stock event in each five-minute bucket.
            row = stock_row(data, observed)
            if row is None:
                return False
            self.pending_stock[(row[0], row[2])] = row
            return True
        if schema_id == 26:
            row = session_row(data, observed)
            if row is None:
                return False
            self.pending_session[(row[0], row[1], row[2])] = row
            return True
        # Schema 10 = shorter index/volume update without full market breadth.
        # Don't let it overwrite full schema 2 records.
        return False

    def flush(self) -> tuple[int, int, int]:
        indices = list(self.pending_index.values())
        stocks = list(self.pending_stock.values())
        sessions = list(self.pending_session.values())
        if not (indices or stocks or sessions):
            return (0, 0, 0)
        with self.conn:
            self.conn.executemany("""
                INSERT INTO ws_index_snapshots VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(index_code, minute_bucket) DO UPDATE SET
                    source_ts=excluded.source_ts,
                    received_at=excluded.received_at,
                    index_value=excluded.index_value,
                    index_change=excluded.index_change,
                    index_percent_change=excluded.index_percent_change,
                    advances=excluded.advances,
                    declines=excluded.declines,
                    no_change=excluded.no_change,
                    total_volume=excluded.total_volume,
                    total_value=excluded.total_value,
                    market_status=excluded.market_status,
                    raw_json=excluded.raw_json
                WHERE excluded.source_ts >= ws_index_snapshots.source_ts
            """, indices)
            self.conn.executemany("""
                INSERT INTO ws_stock_snapshots VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(symbol, minute_bucket) DO UPDATE SET
                    received_at=excluded.received_at,
                    close_price=excluded.close_price,
                    price_change=excluded.price_change,
                    percent_price_change=excluded.percent_price_change,
                    ref_price=excluded.ref_price,
                    total_trading_volume=excluded.total_trading_volume,
                    total_trading_value=excluded.total_trading_value,
                    foreign_net_value=excluded.foreign_net_value,
                    raw_json=excluded.raw_json
                WHERE excluded.received_at >= ws_stock_snapshots.received_at
            """, stocks)
            self.conn.executemany("""
                INSERT OR IGNORE INTO ws_market_sessions VALUES (?,?,?,?,?)
            """, sessions)
        self.pending_index.clear()
        self.pending_stock.clear()
        self.pending_session.clear()
        return (len(indices), len(stocks), len(sessions))

    def close(self):
        try:
            self.flush()
        finally:
            self.conn.close()


class MarketStream:
    def __init__(self, storage: Storage):
        self.storage = storage
        self.ws = None
        self.schemas = {}
        self.synced = False
        self.count = 0
        self.last_data_at = time.monotonic()

    def send(self, msg: dict):
        self.ws.send(clean_json(msg))

    def on_sync(self, data: bytes):
        if data == b"\x00":
            if not self.schemas:
                raise RuntimeError("Server confirmed sync but no Avro schema available")
            self.synced = True
            self.send({"type": "sub", "channel": "marketInfo", "listId": list(INDEXES)})
            self.send({"type": "sub", "channel": "marketSession", "listId": ["HOSE", "HNX"]})
            # Chunk large membership lists: do not assume the provider accepts
            # hundreds of symbols in one WebSocket subscribe message.
            chunks = [STOCKS[i:i + 40] for i in range(0, len(STOCKS), 40)]
            for chunk in chunks:
                self.send({"type": "sub", "channel": "stockInfo", "listId": list(chunk)})
                # Keep message throughput modest; provider's WS limits are not documented.
                time.sleep(0.30)
            LOG.info("SCHEMA SYNC OK (%d schemas); subscribe messages: marketInfo, marketSession, stockInfo=%d symbols/%d chunks; universe=%s",
                     len(self.schemas), len(STOCKS), len(chunks), UNIVERSE_STATUS)
            return
        from avro import schema as avro_schema
        unpacked = zlib.decompress(base64.b64decode(data))
        schema_dict = json.loads(unpacked.decode("utf-8"))
        self.schemas = {int(key): avro_schema.parse(json.dumps(item)) for key, item in schema_dict.items()}
        self.send({"type": "sync", "data": hashlib.sha1(data).hexdigest()})
        LOG.info("Received %d Avro schemas and sent SHA1 confirmation", len(self.schemas))

    def on_binary(self, payload: bytes):
        if not payload:
            return
        schema_id = payload[0]
        if schema_id == SCHEMA_SYNC_ID:
            self.on_sync(payload[1:])
            return
        if not self.synced or schema_id not in self.schemas:
            return
        if schema_id not in (2, 3, 26):
            return
        from avro import io as avro_io
        decoder = avro_io.BinaryDecoder(BytesIO(payload[1:]))
        decoded = avro_io.DatumReader(self.schemas[schema_id]).read(decoder)
        if isinstance(decoded, dict):
            if self.storage.accept(schema_id, decoded):
                self.count += 1
        self.last_data_at = time.monotonic()

    def run_once(self):
        self.schemas = {}
        self.synced = False
        self.count = 0
        self.last_data_at = time.monotonic()
        last_flush = time.monotonic()
        last_ping = time.monotonic()
        try:
            self.ws = websocket.create_connection(WS_URL, timeout=10)
            self.ws.settimeout(2)
            LOG.info("WSS connected; requesting schema sync")
            self.send({"type": "sync", "data": ""})
            synced_deadline = time.monotonic() + 25
            while not STOP.is_set() and in_collecting_window():
                try:
                    opcode, payload = self.ws.recv_data(control_frame=True)
                    if opcode == websocket.ABNF.OPCODE_CLOSE:
                        raise ConnectionError("Server sent WebSocket close frame")
                    if opcode == websocket.ABNF.OPCODE_BINARY:
                        self.on_binary(payload)
                    elif opcode == websocket.ABNF.OPCODE_TEXT:
                        # Some gateways return textual errors or subscription acks.
                        message = json.loads(payload)
                        if isinstance(message, dict):
                            LOG.info("Text frame: type=%s status=%s", message.get("type"), message.get("status"))
                except websocket.WebSocketTimeoutException:
                    pass

                now_mon = time.monotonic()
                if not self.synced and now_mon > synced_deadline:
                    raise TimeoutError("Schema sync confirmation not received")
                if now_mon - last_ping > PING_SECONDS:
                    self.ws.ping()
                    last_ping = now_mon
                if now_mon - last_flush >= FLUSH_SECONDS:
                    n_index, n_stock, n_session = self.storage.flush()
                    if n_index or n_stock or n_session:
                        LOG.info("Saved batches: index=%d stock=%d sessions=%d; decoded=%d", n_index, n_stock, n_session, self.count)
                    last_flush = now_mon
                if self.synced and is_active_market(now_vn()) and now_mon - self.last_data_at > 240:
                    raise TimeoutError("No market frames for 4 minutes; reconnecting")
        finally:
            if self.ws is not None:
                self.ws.close()
                self.ws = None
            n_index, n_stock, n_session = self.storage.flush()
            LOG.info("Connection ended; final flush: index=%d stock=%d session=%d decoded=%d", n_index, n_stock, n_session, self.count)


def handle_stop(signum, frame):
    LOG.info("Stopping on signal %s", signum)
    STOP.set()


def main():
    global STOCKS, UNIVERSE_STATUS
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
    signal.signal(signal.SIGTERM, handle_stop)
    signal.signal(signal.SIGINT, handle_stop)
    LOG.info("Starting VN-Breadth WebSocket collector, Vietnam time; collection Mon-Fri 08:55-15:10")
    LOG.info("SQLite location: %s", DB_FILE)
    LOG.info("Stock watchlist: %d symbols from %s", len(STOCKS), STOCK_FILE if STOCK_FILE.is_file() else "fallback")
    storage = Storage()
    last_universe_date = None
    connection_failures = 0
    try:
        while not STOP.is_set():
            clock = now_vn()
            if not in_collecting_window(clock):
                STOP.wait(20)
                continue
            # Refresh at most once per trading day before opening the socket.
            # Keep previous validated universe (or 30-stock/3-stock fallback)
            # when REST authentication, paging, or provider permissions fail.
            today = clock.date().isoformat()
            if last_universe_date != today:
                from src.data.neo_universe import refresh_memberships
                catalog = refresh_memberships(ROOT, storage.conn, now=clock)
                if catalog:
                    STOCKS = tuple(catalog['vnindex'])
                    UNIVERSE_STATUS = ('NEO verified ' if catalog['as_of'] == today
                                       else 'cached from ') + catalog['as_of']
                else:
                    STOCKS = load_stocks()
                    UNIVERSE_STATUS = 'static fallback'
                LOG.info("Active stock subscription: %d distinct HOSE stocks; %s",
                         len(STOCKS), UNIVERSE_STATUS)
                last_universe_date = today
                connection_failures = 0
            try:
                MarketStream(storage).run_once()
            except Exception as exc:
                connection_failures += 1
                LOG.warning("WebSocket reconnect reason (%d): %s: %s",
                            connection_failures, type(exc).__name__, str(exc)[:150])
                # Preserve index collection if the provider rejects oversized
                # stock subscription batches. Retry a proven pilot watchlist
                # instead of endlessly interrupting the whole market feed.
                if connection_failures >= 4 and len(STOCKS) > 40:
                    STOCKS = load_stocks()
                    UNIVERSE_STATUS = 'fallback after repeated socket errors'
                    LOG.warning('Degraded safely to %d stocks, indices still enabled', len(STOCKS))
            if not STOP.is_set() and in_collecting_window():
                STOP.wait(RECONNECT_SECONDS)
    finally:
        storage.close()
        LOG.info("Collector stopped cleanly")


if __name__ == "__main__":
    main()
