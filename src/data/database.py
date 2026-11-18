
import sqlite3
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo

# ==========================================
# 1. CAU HINH DATABASE
# ==========================================

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DB_FOLDER = PROJECT_ROOT / "data"
DB_PATH = DB_FOLDER / "vn_breadth.db"

VN_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


def current_time_vn():
    return datetime.now(VN_TZ).isoformat(
        timespec="seconds"
    )


# ==========================================
# 2. TAO DATABASE
# ==========================================

def init_database():

    DB_FOLDER.mkdir(
        parents=True,
        exist_ok=True
    )

    with sqlite3.connect(DB_PATH) as conn:

        # Bang luu du lieu chi so thi truong
        conn.execute("""
            CREATE TABLE IF NOT EXISTS market_snapshots (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                index_code TEXT NOT NULL,
                index_value REAL,
                percent_change REAL,
                advances INTEGER,
                declines INTEGER,
                no_change INTEGER,
                total_volume REAL,
                total_value REAL,
                source_time TEXT,
                collected_at TEXT NOT NULL,
                UNIQUE(index_code, source_time)
            )
        """)

        # Bang luu du lieu tung co phieu
        conn.execute("""
            CREATE TABLE IF NOT EXISTS stock_snapshots (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                symbol TEXT NOT NULL,
                market_code TEXT,
                trading_date TEXT,
                reference_price REAL,
                close_price REAL,
                percent_change REAL,
                trading_volume REAL,
                trading_value REAL,
                collected_at TEXT NOT NULL,
                UNIQUE(symbol, trading_date, collected_at)
            )
        """)

        conn.execute("""
            CREATE INDEX IF NOT EXISTS
            idx_market_collected_at
            ON market_snapshots(collected_at)
        """)

        conn.execute("""
            CREATE INDEX IF NOT EXISTS
            idx_stock_trading_date
            ON stock_snapshots(trading_date)
        """)

        conn.commit()

    print("✅ Khoi tao SQLite thanh cong!")
    print("Database:", DB_PATH)
    print("Thoi gian VN:", current_time_vn())


# ==========================================
# 3. KIEM TRA CAC BANG
# ==========================================

def check_tables():

    with sqlite3.connect(DB_PATH) as conn:

        cursor = conn.execute("""
            SELECT name
            FROM sqlite_master
            WHERE type = 'table'
              AND name NOT LIKE 'sqlite_%'
            ORDER BY name
        """)

        tables = cursor.fetchall()

    print("\n===== DANH SACH BANG =====")

    for table in tables:
        print("✅", table[0])

    print("=========================")


# ==========================================
# 4. CHAY CHUONG TRINH
# ==========================================

if __name__ == "__main__":
    init_database()
    check_tables()
