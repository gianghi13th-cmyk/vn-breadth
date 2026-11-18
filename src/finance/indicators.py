
import math
import sqlite3
from pathlib import Path

# =====================================
# 1. CAU HINH
# =====================================

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DB_PATH = PROJECT_ROOT / "data" / "vn_breadth.db"


# =====================================
# 2. TINH CHI BAO DO RONG
# =====================================

def calculate_breadth(advances, declines):
    """
    Breadth Ratio = A / (A + D) * 100
    A-D Difference = A - D
    """

    for value in (advances, declines):
        if (
            not isinstance(value, int)
            or isinstance(value, bool)
            or value < 0
        ):
            raise ValueError(
                "So ma tang/giam phai la so nguyen khong am"
            )

    total = advances + declines

    if total == 0:
        raise ValueError(
            "Khong du so ma tang/giam de tinh"
        )

    breadth_ratio = advances / total * 100
    ad_difference = advances - declines

    return {
        "breadth_ratio": round(breadth_ratio, 2),
        "ad_difference": ad_difference,
        "total_active": total
    }


# =====================================
# 3. PHAN LOAI LECH PHA
# =====================================

def detect_divergence(index_percent, ad_difference):
    """
    Chi kiem tra lech pha tai mot thoi diem.
    Khong phai phan ky nhieu phien.
    """

    if (
        isinstance(index_percent, bool)
        or not isinstance(index_percent, (int, float))
        or not math.isfinite(index_percent)
    ):
        return "Khong du du lieu"

    if index_percent > 0 and ad_difference < 0:
        return "CANH BAO: Chi so tang nhung ma giam ap dao"

    if index_percent < 0 and ad_difference > 0:
        return "CANH BAO: Chi so giam nhung ma tang ap dao"

    return "Chua phat hien lech pha"


# =====================================
# 4. DOC DU LIEU SQLITE V2
# =====================================

def load_latest_index(index_code="VNINDEX"):
    if not DB_PATH.exists():
        raise FileNotFoundError(
            "Chua tim thay vn_breadth.db"
        )

    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row

        row = conn.execute("""
            SELECT
                index_code,
                index_value,
                percent_change,
                advances,
                declines,
                source_date,
                source_time_raw,
                observed_date,
                collected_at
            FROM market_observations
            WHERE index_code = ?
            ORDER BY collected_at DESC, id DESC
            LIMIT 1
        """, (index_code,)).fetchone()

    return dict(row) if row else None


# =====================================
# 5. PHAN TICH CHI SO
# =====================================

def analyze_index(index_code="VNINDEX"):
    row = load_latest_index(index_code)

    if row is None:
        print("Khong tim thay:", index_code)
        return

    if row["advances"] is None or row["declines"] is None:
        print("Thieu so ma tang/giam")
        return

    result = calculate_breadth(
        row["advances"],
        row["declines"]
    )

    divergence = detect_divergence(
        row["percent_change"],
        result["ad_difference"]
    )

    print("\n===== VN-BREADTH =====")
    print("Chi so:", row["index_code"])
    print("Diem:", row["index_value"])
    print("Thay doi (%):", row["percent_change"])

    print("\n===== CHI BAO =====")
    print("So ma tang:", row["advances"])
    print("So ma giam:", row["declines"])
    print(
        "Breadth Ratio:",
        result["breadth_ratio"], "%"
    )
    print(
        "A-D Difference:",
        result["ad_difference"]
    )
    print("So ma bien dong:", result["total_active"])

    print("\n===== DANH GIA =====")

    if result["breadth_ratio"] > 50:
        print("Ma tang chiem uu the")
    elif result["breadth_ratio"] < 50:
        print("Ma giam chiem uu the")
    else:
        print("So ma tang va giam can bang")

    print(divergence)

    print("\n===== THOI GIAN =====")
    print("Ngay nguon:", row["source_date"])
    print("Gio nguon:", row["source_time_raw"])
    print("Ngay quan sat:", row["observed_date"])
    print("Thu thap luc:", row["collected_at"])

    print(
        "\nLuu y: Day la anh chup thi truong, "
        "chua phai phan ky theo chuoi thoi gian."
    )


# =====================================
# 6. CHAY THU
# =====================================

if __name__ == "__main__":
    try:
        analyze_index("VNINDEX")

    except (
        ValueError,
        sqlite3.Error,
        OSError
    ) as error:
        print("Loi:", str(error))
