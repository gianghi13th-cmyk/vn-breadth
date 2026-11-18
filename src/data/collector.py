
import os
import json
import hashlib
import sqlite3

from pathlib import Path
from datetime import datetime, date
from zoneinfo import ZoneInfo

import requests
from dotenv import load_dotenv


# =====================================
# 1. CAU HINH
# =====================================

ROOT = Path(__file__).resolve().parents[2]
DB_PATH = ROOT / "data" / "vn_breadth.db"

load_dotenv(ROOT / ".env")

USERNAME = os.getenv("VPBANKS_USERNAME")
PASSWORD = os.getenv("VPBANKS_PASSWORD")

VN_TZ = ZoneInfo("Asia/Ho_Chi_Minh")

AUTH_URL = "https://external.vpbanks.com.vn/auth/token"

MARKET_URL = (
    "https://neoapi.vpbanks.com.vn"
    "/neo-api/market/marketIndexDetail"
)

STOCK_URL = (
    "https://neoapi.vpbanks.com.vn"
    "/neo-api/stock/stockDetail"
)

DEVICE_HEADERS = {
    "x-device": "neo-uel-project",
    "x-devicetype": "chrome"
}


def now_vn():
    return datetime.now(VN_TZ).isoformat(
        timespec="seconds"
    )


def number(value):
    if value is None or isinstance(value, bool):
        return None

    try:
        result = float(value)
        if result != result:
            return None
        if result in (float("inf"), float("-inf")):
            return None
        return result
    except (ValueError, TypeError, OverflowError):
        return None


def nonnegative_int(value):
    value = number(value)

    if value is None:
        return None

    if value < 0 or not value.is_integer():
        return None

    return int(value)


def normalize_date(value):
    if not value:
        return None

    raw = str(value).strip()

    for fmt in ("%d/%m/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(
                raw, fmt
            ).date().isoformat()
        except ValueError:
            pass

    return None


def record_hash(fields):
    encoded = json.dumps(
        fields,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":")
    ).encode("utf-8")

    return hashlib.sha256(encoded).hexdigest()


def extract_records(data):
    if isinstance(data, list):
        return data

    if isinstance(data, dict):
        for key in ("content", "items", "list", "records"):
            if isinstance(data.get(key), list):
                return data[key]

        return [data]

    return []


# =====================================
# 2. KHOI TAO BANG MOI
# =====================================

def init_storage():
    DB_PATH.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    with sqlite3.connect(DB_PATH) as conn:

        conn.execute("""
            CREATE TABLE IF NOT EXISTS
            market_observations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                index_code TEXT NOT NULL,
                index_value REAL NOT NULL,
                percent_change REAL,
                advances INTEGER,
                declines INTEGER,
                no_change INTEGER,
                total_volume REAL,
                total_value REAL,
                source_time_raw TEXT,
                source_date TEXT,
                observed_date TEXT NOT NULL,
                collected_at TEXT NOT NULL,
                record_hash TEXT NOT NULL,
                UNIQUE(
                    index_code,
                    observed_date,
                    record_hash
                )
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS
            stock_observations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                symbol TEXT NOT NULL,
                market_code TEXT,
                trading_date TEXT NOT NULL,
                reference_price REAL,
                close_price REAL,
                percent_change REAL,
                trading_volume REAL,
                trading_value REAL,
                collected_at TEXT NOT NULL,
                record_hash TEXT NOT NULL,
                UNIQUE(
                    symbol,
                    trading_date,
                    record_hash
                )
            )
        """)

        conn.execute("""
            CREATE INDEX IF NOT EXISTS
            idx_market_observed_date
            ON market_observations(
                observed_date,
                index_code
            )
        """)

        conn.execute("""
            CREATE INDEX IF NOT EXISTS
            idx_stock_trading_date_v2
            ON stock_observations(
                trading_date,
                symbol
            )
        """)

    print("✅ SQLite da san sang")
    print("Bang cu duoc giu nguyen")


# =====================================
# 3. XAC THUC VA GOI API
# =====================================

def get_token():
    if not USERNAME or not PASSWORD:
        raise ValueError("Thieu tai khoan trong .env")

    response = requests.post(
        AUTH_URL,
        json={
            "username": USERNAME,
            "password": PASSWORD
        },
        headers=DEVICE_HEADERS,
        timeout=20
    )

    response.raise_for_status()

    payload = response.json()

    if not isinstance(payload, dict):
        raise ValueError("Phan hoi token sai cau truc")

    data = payload.get("data")

    if not isinstance(data, dict):
        raise ValueError("Khong tim thay token")

    token = data.get("access_token")

    if payload.get("status") != 1 or not token:
        raise ValueError("Xac thuc khong thanh cong")

    print("✅ Xac thuc NEO API thanh cong")
    return token


def get_api_data(url, params, token):
    response = requests.get(
        url,
        params=params,
        headers={
            **DEVICE_HEADERS,
            "Authorization": f"Bearer {token}"
        },
        timeout=20
    )

    response.raise_for_status()
    payload = response.json()

    if not isinstance(payload, dict):
        raise ValueError("API tra ve sai cau truc")

    if payload.get("status") != 1:
        raise ValueError(
            "API khong thanh cong. Code: "
            + str(payload.get("code"))
        )

    if not isinstance(
        payload.get("data"), (dict, list)
    ):
        raise ValueError("API khong co data hop le")

    return payload["data"]


# =====================================
# 4. LUU CHI SO THI TRUONG
# =====================================

def save_market(conn, records):
    inserted = 0
    duplicates = 0
    invalid = 0

    for item in records:
        if not isinstance(item, dict):
            invalid += 1
            continue

        code = str(
            item.get("indexCode") or ""
        ).strip().upper()

        value = number(item.get("indexValue"))

        advances = nonnegative_int(
            item.get("advances")
        )

        declines = nonnegative_int(
            item.get("declines")
        )

        if not code or value is None:
            invalid += 1
            continue

        collected_at = now_vn()
        observed_date = collected_at[:10]

        raw_time = item.get("indexTime")
        source_time_raw = (
            str(raw_time).strip()
            if raw_time is not None
            else None
        )

        # Chi nhan ngay nguon neu API
        # tra ve truong ngay ro rang.
        source_date = None

        for key in (
            "tradingDate",
            "indexDate"
        ):
            candidate = normalize_date(
                item.get(key)
            )

            if candidate:
                source_date = candidate
                break

        fields = {
            "index_value": value,
            "percent_change": number(
                item.get("indexPercentChange")
            ),
            "advances": advances,
            "declines": declines,
            "no_change": nonnegative_int(
                item.get("noChange")
            ),
            "total_volume": number(
                item.get("sumVolume")
            ),
            "total_value": number(
                item.get("sumValue")
            ),
            "source_time_raw": source_time_raw,
            "source_date": source_date
        }

        fingerprint = record_hash(fields)

        cursor = conn.execute("""
            INSERT OR IGNORE INTO
            market_observations (
                index_code,
                index_value,
                percent_change,
                advances,
                declines,
                no_change,
                total_volume,
                total_value,
                source_time_raw,
                source_date,
                observed_date,
                collected_at,
                record_hash
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            code,
            fields["index_value"],
            fields["percent_change"],
            fields["advances"],
            fields["declines"],
            fields["no_change"],
            fields["total_volume"],
            fields["total_value"],
            source_time_raw,
            source_date,
            observed_date,
            collected_at,
            fingerprint
        ))

        if cursor.rowcount == 1:
            inserted += 1
            print(
                "✅", code,
                "|", value,
                "| Nguon:", source_time_raw
            )
        else:
            duplicates += 1

    print("\nMARKET SUMMARY")
    print("API records:", len(records))
    print("Moi:", inserted)
    print("Trung:", duplicates)
    print("Khong hop le:", invalid)

    return inserted


# =====================================
# 5. LUU CO PHIEU
# =====================================

def save_stocks(conn, records):
    inserted = 0
    duplicates = 0
    invalid = 0

    for item in records:
        if not isinstance(item, dict):
            invalid += 1
            continue

        symbol = str(
            item.get("symbol") or ""
        ).strip().upper()

        trading_date = normalize_date(
            item.get("tradingDate")
        )

        if not symbol or not trading_date:
            invalid += 1
            continue

        fields = {
            "market_code": item.get("marketCode"),
            "reference_price": number(
                item.get("refPrice")
            ),
            "close_price": number(
                item.get("closePrice")
            ),
            "percent_change": number(
                item.get("percentPriceChange")
            ),
            "trading_volume": number(
                item.get("totalTradingVolume")
            ),
            "trading_value": number(
                item.get("totalTradingValue")
            )
        }

        if fields["close_price"] is None:
            invalid += 1
            continue

        fingerprint = record_hash(fields)

        cursor = conn.execute("""
            INSERT OR IGNORE INTO
            stock_observations (
                symbol,
                market_code,
                trading_date,
                reference_price,
                close_price,
                percent_change,
                trading_volume,
                trading_value,
                collected_at,
                record_hash
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            symbol,
            fields["market_code"],
            trading_date,
            fields["reference_price"],
            fields["close_price"],
            fields["percent_change"],
            fields["trading_volume"],
            fields["trading_value"],
            now_vn(),
            fingerprint
        ))

        if cursor.rowcount == 1:
            inserted += 1
            print(
                "✅", symbol,
                "|", fields["close_price"],
                "| Ngay GD:", trading_date
            )
        else:
            duplicates += 1

    print("\nSTOCK SUMMARY")
    print("API records:", len(records))
    print("Moi:", inserted)
    print("Trung:", duplicates)
    print("Khong hop le:", invalid)

    return inserted


# =====================================
# 6. CHAY THU THAP MOT LAN
# =====================================

def main():
    print("===== VN-BREADTH COLLECTOR V2 =====")

    init_storage()

    token = get_token()

    print("Bat dau:", now_vn())

    market_data = get_api_data(
        MARKET_URL,
        {"indexCode": "ALL"},
        token
    )

    stock_data = get_api_data(
        STOCK_URL,
        {
            "marketCode": "HOSE",
            "symbols": "FPT,HPG,VPB",
            "stockType": "ST",
            "pageNo": 1,
            "pageSize": 10
        },
        token
    )

    market_records = extract_records(
        market_data
    )

    stock_records = extract_records(
        stock_data
    )

    # Chi luu khi ca hai nhom API
    # deu tra ve tap ban ghi khong rong.
    if not market_records:
        raise ValueError("Market API rong")

    if not stock_records:
        raise ValueError("Stock API rong")



    # Kiem tra ngay giao dich truoc khi luu
    today_vn = datetime.now(VN_TZ).date().isoformat()

    stock_dates = {
        normalize_date(item.get("tradingDate"))
        for item in stock_records
        if isinstance(item, dict)
    }

    if stock_dates != {today_vn}:
        print("\n⚠️ Du lieu khong thuoc ngay hom nay")
        print("Ngay VPS:", today_vn)
        print("Ngay giao dich API:", sorted(
            str(d) for d in stock_dates
        ))
        print("Bo qua dot thu thap")
        return

    print("✅ Ngay giao dich co phieu trung ngay VPS")

    with sqlite3.connect(DB_PATH) as conn:
        print("\n===== LUU MARKET =====")
        new_market = save_market(
            conn, market_records
        )

        print("\n===== LUU STOCK =====")
        new_stock = save_stocks(
            conn, stock_records
        )

        conn.commit()

        print("\n===== DATABASE V2 =====")

        for table in (
            "market_observations",
            "stock_observations"
        ):
            count = conn.execute(
                f"SELECT COUNT(*) FROM {table}"
            ).fetchone()[0]

            print(table, ":", count)

    print("\n===== HOAN THANH =====")
    print("Market moi:", new_market)
    print("Stock moi:", new_stock)
    print("Ket thuc:", now_vn())


if __name__ == "__main__":
    try:
        main()

    except (
        requests.RequestException,
        sqlite3.Error,
        ValueError
    ) as error:
        print(
            "❌ Thu thap that bai:",
            type(error).__name__
        )
        print("Kiem tra ket noi va cau truc API")
